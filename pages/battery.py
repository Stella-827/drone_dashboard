import dash
from dash import dcc, html, Input, Output, State, callback, dash_table
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
import pandas as pd
import numpy as np
import requests
import io

dash.register_page(__name__, path="/battery", name="Battery", order=0)

# ── Google Sheets CSV URLs ────────────────────────────────────────────────────
BATTERY_GROUPS = {
    "Powerstream 300mg": {
        "100mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSFBPAR9MRxMVUuB6OqPNDVS32A4RoJXePvvZcpA2m0-QFTRgc30M66XGHAeN8G6YPHm_MbVSJfExAU/pub?gid=1319892154&single=true&output=csv",
        "250mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSFBPAR9MRxMVUuB6OqPNDVS32A4RoJXePvvZcpA2m0-QFTRgc30M66XGHAeN8G6YPHm_MbVSJfExAU/pub?gid=461258550&single=true&output=csv",
        "300mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSFBPAR9MRxMVUuB6OqPNDVS32A4RoJXePvvZcpA2m0-QFTRgc30M66XGHAeN8G6YPHm_MbVSJfExAU/pub?gid=1810803849&single=true&output=csv",
        "350mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSFBPAR9MRxMVUuB6OqPNDVS32A4RoJXePvvZcpA2m0-QFTRgc30M66XGHAeN8G6YPHm_MbVSJfExAU/pub?gid=576393558&single=true&output=csv",
    },
}

# ── Colab helper functions (verbatim logic) ───────────────────────────────────

def _detect_columns(df):
    """Return (time_col, volt_col, current_col) or raise."""
    time_col = next((c for c in df.columns if "time" in c.lower()), None)
    volt_col = next((c for c in df.columns if c.strip().lower() in ("ewe/v", "voltage/v", "v/v")), None)
    if volt_col is None:
        volt_col = next((c for c in df.columns if "ewe" in c.lower() or "volt" in c.lower()), None)
    current_col = next((c for c in df.columns
                        if any(k in c.lower() for k in ("<i>/ma", "i/ma", "current/ma", "<i>"))), None)
    if not all([time_col, volt_col, current_col]):
        raise ValueError(f"Could not find required columns. Found: {list(df.columns)}")
    return time_col, volt_col, current_col


def build_current_segments(df, time_col, volt_col, current_col,
                            min_current_ma=0.1, min_points=2):
    """
    Split df into charge / discharge segments.
    Uses 'half cycle' column if present (BioLogic native),
    otherwise groups by sign of current.
    Returns list of dicts sorted by start_time.
    """
    segments = []

    half_col = next((c for c in df.columns if "half cycle" in c.lower()), None)

    if half_col is not None:
        for hc_val, grp in df.groupby(half_col, sort=False):
            grp = grp.reset_index(drop=True)
            I_mean = pd.to_numeric(grp[current_col], errors="coerce").mean()
            if abs(I_mean) < min_current_ma or len(grp) < min_points:
                continue
            kind = "discharge" if I_mean < 0 else "charge"
            t = pd.to_numeric(grp[time_col], errors="coerce")
            segments.append(dict(kind=kind, df=grp, start_time=t.iloc[0]))
    else:
        I_num = pd.to_numeric(df[current_col], errors="coerce")
        sign = np.sign(I_num).fillna(0)
        # group consecutive same-sign blocks
        group_id = (sign != sign.shift()).cumsum()
        for gid, grp in df.groupby(group_id):
            grp = grp.reset_index(drop=True)
            I_mean = pd.to_numeric(grp[current_col], errors="coerce").mean()
            if abs(I_mean) < min_current_ma or len(grp) < min_points:
                continue
            kind = "discharge" if I_mean < 0 else "charge"
            t = pd.to_numeric(grp[time_col], errors="coerce")
            segments.append(dict(kind=kind, df=grp, start_time=t.iloc[0]))

    segments.sort(key=lambda s: s["start_time"])
    return segments


def first_charge_discharge_pair(df, min_current_ma=1.0):
    """
    Find the best charge / discharge pair from df.
    Discharge = segment with HIGHEST starting voltage.
    Charge = segment that comes just BEFORE that discharge.
    Returns (charge_seg, discharge_seg, time_col, volt_col, current_col).
    charge_seg may be None.
    """
    time_col, volt_col, current_col = _detect_columns(df)
    segments = build_current_segments(df, time_col, volt_col, current_col,
                                      min_current_ma=min_current_ma)

    discharge_segs = [s for s in segments if s["kind"] == "discharge"]
    if not discharge_segs:
        raise ValueError("No discharge segments found in data.")

    # pick discharge with highest starting voltage
    def _start_v(seg):
        v = pd.to_numeric(seg["df"][volt_col], errors="coerce")
        return v.dropna().iloc[0] if len(v.dropna()) > 0 else -np.inf

    dis_seg = max(discharge_segs, key=_start_v)

    # charge = segment just before the chosen discharge
    dis_idx = segments.index(dis_seg)
    cha_seg = None
    for s in reversed(segments[:dis_idx]):
        if s["kind"] == "charge":
            cha_seg = s
            break

    return cha_seg, dis_seg, time_col, volt_col, current_col


def segment_capacity_mAh(seg_df, time_col, current_col, kind):
    """
    Return cumulative capacity array (mA·h).
    First looks for pre-computed Q column; falls back to time-integration.
    """
    q_col = "Q discharge/mA.h" if kind == "discharge" else "Q charge/mA.h"
    if q_col in seg_df.columns:
        q = pd.to_numeric(seg_df[q_col], errors="coerce").abs().values
        return q

    # fallback: trapezoidal integration of |I| dt
    t = pd.to_numeric(seg_df[time_col], errors="coerce").values
    I = pd.to_numeric(seg_df[current_col], errors="coerce").abs().values
    dt = np.diff(t, prepend=t[0])
    q_mAh = np.cumsum(np.abs(I) * dt) / 3600.0
    return q_mAh


def smooth_series(y, window=25, passes=1):
    s = pd.Series(y, dtype=float)
    for _ in range(passes):
        s = s.rolling(window, center=True, min_periods=1).mean()
    return s.values


# ── Data fetching ─────────────────────────────────────────────────────────────

def fetch_csv(url: str) -> pd.DataFrame:
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    df.columns = [c.strip() for c in df.columns]
    return df


def load_battery_group(group_name: str) -> dict:
    """
    Returns dict keyed by discharge-rate label, value is
    {'charge': seg_df|None, 'discharge': seg_df,
     'time_col': ..., 'volt_col': ..., 'current_col': ...}
    """
    urls = BATTERY_GROUPS[group_name]
    result = {}
    for label, url in urls.items():
        try:
            df = fetch_csv(url)
            cha, dis, tc, vc, ic = first_charge_discharge_pair(df)
            result[label] = dict(charge=cha["df"] if cha else None,
                                 discharge=dis["df"],
                                 time_col=tc, volt_col=vc, current_col=ic)
        except Exception as e:
            print(f"[battery] {group_name} / {label}: {e}")
    return result


# ── Chart builders ────────────────────────────────────────────────────────────

COLORS = ["#00bfff", "#ff6b35", "#00e676", "#ffd600", "#ff4081"]


def fig_capacity(group_data: dict) -> go.Figure:
    """Capacity Curves: Q (mA·h) vs Voltage, one trace per discharge rate."""
    fig = go.Figure()
    for i, (label, d) in enumerate(sorted(group_data.items())):
        dis = d["discharge"]
        tc, vc, ic = d["time_col"], d["volt_col"], d["current_col"]
        Q = segment_capacity_mAh(dis, tc, ic, "discharge")
        V = pd.to_numeric(dis[vc], errors="coerce").values[:len(Q)]
        V_sm = smooth_series(V)
        fig.add_trace(go.Scatter(
            x=Q, y=V_sm,
            mode="lines", name=label,
            line=dict(color=COLORS[i % len(COLORS)], width=2)
        ))
    fig.update_layout(
        template="plotly_dark",
        xaxis_title="Capacity (mA·h)",
        yaxis_title="Voltage (V)",
        legend_title="Discharge Rate",
        margin=dict(l=50, r=20, t=30, b=50),
    )
    return fig


def fig_voltage_time(group_data: dict) -> go.Figure:
    """Voltage vs Time (s): discharge segment, time zeroed."""
    fig = go.Figure()
    for i, (label, d) in enumerate(sorted(group_data.items())):
        dis = d["discharge"]
        tc, vc = d["time_col"], d["volt_col"]
        t = pd.to_numeric(dis[tc], errors="coerce")
        V = pd.to_numeric(dis[vc], errors="coerce")
        t = t - t.iloc[0]          # zero the time axis
        V_sm = smooth_series(V.values)
        fig.add_trace(go.Scatter(
            x=t.values, y=V_sm,
            mode="lines", name=label,
            line=dict(color=COLORS[i % len(COLORS)], width=2)
        ))
    fig.update_layout(
        template="plotly_dark",
        xaxis_title="Time (s)",
        yaxis_title="Voltage (V)",
        legend_title="Discharge Rate",
        margin=dict(l=50, r=20, t=30, b=50),
    )
    return fig


def fig_energy_power(group_data: dict) -> go.Figure:
    """Energy vs Power scatter: one point per discharge rate."""
    fig = go.Figure()
    labels, energies, powers = [], [], []
    for i, (label, d) in enumerate(sorted(group_data.items())):
        dis = d["discharge"]
        tc, vc, ic = d["time_col"], d["volt_col"], d["current_col"]
        Q = segment_capacity_mAh(dis, tc, ic, "discharge")
        V = pd.to_numeric(dis[vc], errors="coerce").values[:len(Q)]
        E_mWh = abs(np.trapezoid(V, Q))

        t = pd.to_numeric(dis[tc], errors="coerce")
        t_h = (t.iloc[-1] - t.iloc[0]) / 3600.0
        if t_h > 0:
            P_mW = E_mWh / t_h
        else:
            I_dis = pd.to_numeric(dis[ic], errors="coerce").abs().mean()
            P_mW = I_dis * np.nanmean(V)

        labels.append(label)
        energies.append(E_mWh)
        powers.append(P_mW)
        fig.add_trace(go.Scatter(
            x=[P_mW], y=[E_mWh],
            mode="markers+text",
            name=label,
            text=[label],
            textposition="top center",
            marker=dict(color=COLORS[i % len(COLORS)], size=12)
        ))
    fig.update_layout(
        template="plotly_dark",
        xaxis_title="Power (mW)",
        yaxis_title="Energy (mW·h)",
        legend_title="Discharge Rate",
        margin=dict(l=50, r=20, t=30, b=50),
    )
    return fig


def tbl_summary(group_data: dict):
    """Summary table rows."""
    rows = []
    for label, d in sorted(group_data.items()):
        dis = d["discharge"]
        tc, vc, ic = d["time_col"], d["volt_col"], d["current_col"]
        Q = segment_capacity_mAh(dis, tc, ic, "discharge")
        V = pd.to_numeric(dis[vc], errors="coerce").values[:len(Q)]
        E_mWh = abs(np.trapezoid(V, Q))

        t = pd.to_numeric(dis[tc], errors="coerce")
        t_h = (t.iloc[-1] - t.iloc[0]) / 3600.0
        P_mW = (E_mWh / t_h) if t_h > 0 else np.nan

        rows.append({
            "Discharge Rate": label,
            "Capacity (mA·h)": f"{Q[-1]:.3f}" if len(Q) else "—",
            "Energy (mW·h)": f"{E_mWh:.3f}",
            "Avg Power (mW)": f"{P_mW:.2f}" if np.isfinite(P_mW) else "—",
            "Avg Voltage (V)": f"{np.nanmean(V):.4f}",
        })
    return rows


# ── Layout ────────────────────────────────────────────────────────────────────

layout = html.Div([
    dcc.Store(id="batt-group-data"),

    html.H4("🔋 Battery Characterization", className="mb-3"),

    dbc.Row([
        dbc.Col([
            html.Label("Select Battery:", className="fw-bold"),
            dcc.Dropdown(
                id="batt-group-dropdown",
                options=[{"label": k, "value": k} for k in BATTERY_GROUPS],
                value=list(BATTERY_GROUPS.keys())[0],
                clearable=False,
                style={"color": "#000"}
            ),
        ], width=4),
        dbc.Col([
            dbc.Button("Load / Refresh Data", id="batt-load-btn",
                       color="primary", className="mt-4"),
        ], width=3),
        dbc.Col([
            html.Div(id="batt-status", className="mt-4 text-muted small"),
        ], width=5),
    ], className="mb-4"),

    dbc.Tabs([
        dbc.Tab(label="Capacity Curves",   tab_id="cap"),
        dbc.Tab(label="Voltage vs Time",   tab_id="vt"),
        dbc.Tab(label="Energy vs Power",   tab_id="ep"),
        dbc.Tab(label="Summary Table",     tab_id="tbl"),
    ], id="batt-tabs", active_tab="cap", className="mb-3"),

    html.Div(id="batt-tab-content"),
], className="p-3")


# ── Callbacks ─────────────────────────────────────────────────────────────────

@callback(
    Output("batt-group-data", "data"),
    Output("batt-status", "children"),
    Input("batt-load-btn", "n_clicks"),
    State("batt-group-dropdown", "value"),
    prevent_initial_call=True,
)
def load_data(n_clicks, group_name):
    if not group_name:
        return {}, "No battery selected."
    try:
        raw = load_battery_group(group_name)
        if not raw:
            return {}, "⚠️ No data loaded — check URL access."
        # Serialise DataFrames to JSON for dcc.Store
        serialised = {}
        for label, d in raw.items():
            serialised[label] = {
                "discharge": d["discharge"].to_json(orient="split"),
                "charge": d["charge"].to_json(orient="split") if d["charge"] is not None else None,
                "time_col": d["time_col"],
                "volt_col": d["volt_col"],
                "current_col": d["current_col"],
            }
        return serialised, f"✅ Loaded {len(raw)} discharge rates for {group_name}."
    except Exception as e:
        return {}, f"❌ Error: {e}"


@callback(
    Output("batt-tab-content", "children"),
    Input("batt-tabs", "active_tab"),
    Input("batt-group-data", "data"),
    prevent_initial_call=True,
)
def render_tab(active_tab, store_data):
    if not store_data:
        return dbc.Alert("Click 'Load / Refresh Data' to fetch battery data.", color="secondary")

    # Deserialise
    group_data = {}
    for label, d in store_data.items():
        group_data[label] = {
            "discharge": pd.read_json(io.StringIO(d["discharge"]), orient="split"),
            "charge": pd.read_json(io.StringIO(d["charge"]), orient="split") if d["charge"] else None,
            "time_col": d["time_col"],
            "volt_col": d["volt_col"],
            "current_col": d["current_col"],
        }

    if active_tab == "cap":
        return dcc.Graph(figure=fig_capacity(group_data), style={"height": "480px"})
    elif active_tab == "vt":
        return dcc.Graph(figure=fig_voltage_time(group_data), style={"height": "480px"})
    elif active_tab == "ep":
        return dcc.Graph(figure=fig_energy_power(group_data), style={"height": "480px"})
    elif active_tab == "tbl":
        rows = tbl_summary(group_data)
        if not rows:
            return dbc.Alert("No summary data.", color="warning")
        return dash_table.DataTable(
            data=rows,
            columns=[{"name": c, "id": c} for c in rows[0].keys()],
            style_header={"backgroundColor": "#2c3e50", "color": "white", "fontWeight": "bold"},
            style_data={"backgroundColor": "#1a252f", "color": "white"},
            style_cell={"textAlign": "center", "padding": "8px"},
            style_table={"overflowX": "auto"},
        )
    return html.Div("Unknown tab.")
