import dash
from dash import dcc, html, Input, Output, State, callback, dash_table
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
import pandas as pd
import numpy as np
import requests
import io
import re

dash.register_page(__name__, path="/battery", name="Battery", order=0)

# ── Google Sheets CSV URLs ────────────────────────────────────────────────────
BATTERY_GROUPS = {
    "Powerstream 300mg": {
        "Powerstream 300mg 100mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vT-ePNOrienMhNPNm-EMpMeQcIlcHRQ5JliV74yGICxAw_yUmN227IheSb1N7X4fMOVN6Hi0_CqVktP/pub?gid=801839912&single=true&output=csv",
        "Powerstream 300mg 150mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vRPGghzzrQr23vE295LtwRCLz1ozj3yrdxVM3bKTjgSwbW-MYmsd82W3JTs9XWigMKrSz9DF7IFsE8h/pub?gid=838611397&single=true&output=csv",
        "Powerstream 300mg 200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSMYZUD4EVdGIcXvzNzcI-6OKJ8RB40laGtZmxvKvFwQXMJQ_N2Vk3wX8aK728xtVOyPLU1y0NPc4RK/pub?gid=312038024&single=true&output=csv",
    },
}

# ── Helper functions — exact Colab logic ─────────────────────────────────────

def find_col(df, candidates):
    """Find first matching column by exact name, then by substring."""
    lower_map = {c.lower().strip(): c for c in df.columns}
    for cand in candidates:
        key = cand.lower().strip()
        if key in lower_map:
            return lower_map[key]
    for c in df.columns:
        c_low = c.lower().strip()
        if any(cand.lower().strip() in c_low for cand in candidates):
            return c
    raise ValueError(f"Could not find any of these columns: {candidates}")


def numeric_clean(df, cols):
    out = df.copy()
    for c in cols:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    return out.dropna(subset=cols).reset_index(drop=True)


def build_current_segments(df, time_col, volt_col, current_col,
                            min_current_ma=0.1, min_points=2):
    df = numeric_clean(df, [time_col, volt_col, current_col])
    segments = []
    half_cycle_col = next(
        (c for c in df.columns if c.lower().strip() == "half cycle"), None
    )
    if half_cycle_col:
        for _, g in df.groupby(half_cycle_col, sort=True):
            g = g[g[current_col].abs() > min_current_ma].copy()
            if len(g) < min_points:
                continue
            segments.append({
                "data": g.reset_index(drop=True),
                "start_time": g[time_col].iloc[0],
                "median_current_ma": g[current_col].median(),
                "abs_median_current_ma": g[current_col].abs().median()
            })
    else:
        nz = df[df[current_col].abs() > min_current_ma].copy()
        if len(nz) == 0:
            return []
        nz["_sign"] = np.sign(nz[current_col])
        nz["_seg_id"] = (nz["_sign"] != nz["_sign"].shift()).cumsum()
        for _, g in nz.groupby("_seg_id", sort=True):
            if len(g) < min_points:
                continue
            segments.append({
                "data": g.drop(columns=["_sign", "_seg_id"], errors="ignore").reset_index(drop=True),
                "start_time": g[time_col].iloc[0],
                "median_current_ma": g[current_col].median(),
                "abs_median_current_ma": g[current_col].abs().median()
            })
    return sorted(segments, key=lambda s: s["start_time"])


def first_charge_discharge_pair(df, min_current_ma=1.0):
    time_col    = find_col(df, ["time/s", "time"])
    volt_col    = find_col(df, ["Ewe/V", "Voltage/V", "Voltage", "Cell voltage / V"])
    # Broaden current column search to include BioLogic's "control/V/mA"
    current_col = find_col(df, ["<I>/mA", "I/mA", "control/mA", "control/V/mA", "Current/mA"])

    segments = build_current_segments(df, time_col, volt_col, current_col, min_current_ma)

    if len(segments) < 2:
        raise ValueError("Could not find both charge and discharge segments.")

    charge_candidates = [s for s in segments if s["median_current_ma"] > min_current_ma]
    discharge_candidates = [s for s in segments if s["median_current_ma"] < -min_current_ma]

    if not charge_candidates or not discharge_candidates:
        first_two = sorted(segments[:2], key=lambda s: s["abs_median_current_ma"])
        return first_two[0], first_two[1], time_col, volt_col, current_col

    # Pick the discharge segment with the highest starting voltage
    best_discharge = max(
        discharge_candidates,
        key=lambda s: pd.to_numeric(s["data"][volt_col], errors="coerce").iloc[0]
    )

    # Pick the charge segment that comes just before that discharge
    discharge_start_time = best_discharge["start_time"]
    charges_before = [s for s in charge_candidates if s["start_time"] < discharge_start_time]
    best_charge = charges_before[-1] if charges_before else charge_candidates[0]

    return best_charge, best_discharge, time_col, volt_col, current_col


def segment_capacity_mAh(seg_df, time_col, current_col, kind):
    candidates = (
        ["Q charge/mA.h", "Q charge/mAh", "Charge capacity/mA.h"]
        if kind == "charge" else
        ["Q discharge/mA.h", "Q discharge/mAh", "Discharge capacity/mA.h"]
    ) + ["Capacity/mA.h", "Q charge/discharge/mA.h"]

    for c in candidates:
        if c in seg_df.columns:
            cap = pd.to_numeric(seg_df[c], errors="coerce").reset_index(drop=True)
            cap = cap - cap.iloc[0]
            if cap.dropna().diff().median() < 0:
                cap = -cap
            cap = cap.abs()
            if cap.notna().sum() > 1 and cap.max() > 0:
                return cap.to_numpy()

    # Fallback: integrate |I| dt
    t = pd.to_numeric(seg_df[time_col], errors="coerce").to_numpy()
    i = pd.to_numeric(seg_df[current_col], errors="coerce").abs().to_numpy()
    dt = np.diff(t, prepend=t[0])
    dt[dt < 0] = 0
    return np.cumsum(i * dt / 3600.0)


def smooth_series(y, window=25, passes=1):
    y = pd.Series(pd.to_numeric(y, errors="coerce")).reset_index(drop=True)
    if window is None or window <= 1:
        return y.to_numpy()
    y_smooth = y.copy()
    for _ in range(passes):
        y_smooth = y_smooth.rolling(window=window, center=True, min_periods=1).mean()
    return y_smooth.to_numpy()


# ── Data loading — exact Colab chunk 2 logic ─────────────────────────────────

def load_battery_group(group_name: str) -> list:
    """
    Returns list of record dicts (one per discharge rate), matching Colab structure:
      battery, label, discharge_mA, df_charge, df_discharge, df_full,
      energy_mWh, max_voltage, power_mW, time_col, volt_col, current_col
    """
    csv_urls = BATTERY_GROUPS[group_name]
    records = []

    for label, url in csv_urls.items():
        match = re.search(r'(\d+\.?\d*)\s*mA$', label, re.IGNORECASE)
        if not match:
            print(f"  SKIP {label} — could not parse discharge current from label")
            continue

        discharge_mA = float(match.group(1))
        battery = label[:match.start()].strip()

        try:
            r = requests.get(url, timeout=20)
            r.raise_for_status()
            df = pd.read_csv(io.StringIO(r.text), engine="python")

            charge_seg, discharge_seg, time_col, volt_col, current_col = \
                first_charge_discharge_pair(df, min_current_ma=1.0)

            charge_df    = charge_seg["data"]
            discharge_df = discharge_seg["data"]

            max_voltage = pd.to_numeric(charge_df[volt_col], errors="coerce").max()

            Q_dis = segment_capacity_mAh(discharge_df, time_col, current_col, kind="discharge")
            V_dis = pd.to_numeric(discharge_df[volt_col], errors="coerce").values
            E_mWh = abs(np.trapezoid(V_dis[:len(Q_dis)], Q_dis))

            t     = pd.to_numeric(discharge_df[time_col], errors="coerce")
            t_h   = (t.iloc[-1] - t.iloc[0]) / 3600
            P_mW  = E_mWh / t_h if t_h > 0 else discharge_mA * float(np.nanmean(V_dis))

            records.append({
                "battery":      battery,
                "label":        label,
                "discharge_mA": discharge_mA,
                "df_charge":    charge_df,
                "df_discharge": discharge_df,
                "energy_mWh":   E_mWh,
                "max_voltage":  max_voltage,
                "power_mW":     P_mW,
                "time_col":     time_col,
                "volt_col":     volt_col,
                "current_col":  current_col,
            })
            print(f"  ✓ {label:<45} {discharge_mA:>6.0f} mA  "
                  f"energy={E_mWh:.2f} mWh  max_V={max_voltage:.3f} V")

        except Exception as e:
            print(f"  ✗ {label}: {e}")

    return sorted(records, key=lambda r: r["discharge_mA"])


# ── Chart builders — exact Colab plot logic, translated to Plotly ─────────────

COLORS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd"]  # tab10-like


def fig_capacity(records: list) -> go.Figure:
    """Voltage vs Capacity — both charge (dashed) and discharge (solid)."""
    fig = go.Figure()
    for i, r in enumerate(records):
        color = COLORS[i % len(COLORS)]
        I_dis = r["discharge_mA"]
        time_col    = r["time_col"]
        volt_col    = r["volt_col"]
        current_col = r["current_col"]

        # Discharge
        dis   = r["df_discharge"]
        Q_dis = segment_capacity_mAh(dis, time_col, current_col, kind="discharge")
        V_dis = smooth_series(pd.to_numeric(dis[volt_col], errors="coerce"), window=25)
        n = min(len(Q_dis), len(V_dis))
        fig.add_trace(go.Scatter(
            x=Q_dis[:n], y=V_dis[:n],
            mode="lines", name=f"Discharge @ {I_dis:.0f} mA",
            line=dict(color=color, width=2)
        ))

        # Charge
        chg   = r["df_charge"]
        Q_chg = segment_capacity_mAh(chg, time_col, current_col, kind="charge")
        V_chg = smooth_series(pd.to_numeric(chg[volt_col], errors="coerce"), window=25)
        n2 = min(len(Q_chg), len(V_chg))
        fig.add_trace(go.Scatter(
            x=Q_chg[:n2], y=V_chg[:n2],
            mode="lines", name=f"Charge (cut @ {Q_chg.max():.2f} mAh)",
            line=dict(color=color, width=2, dash="dash")
        ))

    fig.update_layout(
        template="plotly_dark",
        xaxis_title="Capacity (mAh)",
        yaxis_title="Voltage (V)",
        legend=dict(font=dict(size=9), x=0.65, y=0.5),
        margin=dict(l=50, r=20, t=30, b=50),
    )
    return fig


def fig_voltage_time(records: list) -> go.Figure:
    """Voltage vs Time (discharge only, time zeroed)."""
    fig = go.Figure()
    for i, r in enumerate(records):
        color = COLORS[i % len(COLORS)]
        I_dis    = r["discharge_mA"]
        time_col = r["time_col"]
        volt_col = r["volt_col"]

        dis = r["df_discharge"].copy().reset_index(drop=True)
        t   = pd.to_numeric(dis[time_col], errors="coerce")
        t   = t - t.iloc[0]
        v   = smooth_series(dis[volt_col], window=25, passes=1)

        fig.add_trace(go.Scatter(
            x=t.values, y=v,
            mode="lines", name=f"Discharge @ {I_dis:.0f} mA",
            line=dict(color=color, width=2)
        ))

    fig.update_layout(
        template="plotly_dark",
        xaxis_title="Time (s)",
        yaxis_title="Voltage (V)",
        legend=dict(font=dict(size=9), x=0.65, y=0.9),
        margin=dict(l=50, r=20, t=30, b=50),
    )
    return fig


def fig_energy_power(records: list) -> go.Figure:
    """Total Energy vs Discharge Power with linear fit."""
    powers_mW  = np.array([r["power_mW"]   for r in records])
    energies   = np.array([r["energy_mWh"] for r in records])
    labels_mA  = [f'{r["discharge_mA"]:.0f} mA' for r in records]

    fig = go.Figure()

    # Scatter points
    fig.add_trace(go.Scatter(
        x=powers_mW, y=energies,
        mode="markers+text",
        text=[f'({p:.0f} mW, {e:.1f} mWh)<br>{lbl}'
              for p, e, lbl in zip(powers_mW, energies, labels_mA)],
        textposition="top right",
        textfont=dict(size=9),
        marker=dict(color="darkorange", size=10),
        name="Measured data"
    ))

    # Linear fit
    eq_str = ""
    if len(powers_mW) >= 2:
        coeffs = np.polyfit(powers_mW, energies, 1)
        m, b   = coeffs
        P_fit  = np.linspace(0, max(powers_mW) * 1.3, 300)
        E_fit  = np.polyval(coeffs, P_fit)
        R2     = 1 - np.sum((energies - np.polyval(coeffs, powers_mW)) ** 2) / \
                     np.sum((energies - energies.mean()) ** 2)
        eq_str = f"E = {m:.3f}·P + {b:.1f},  R²={R2:.2f}"
        fig.add_trace(go.Scatter(
            x=P_fit, y=E_fit,
            mode="lines",
            name=eq_str,
            line=dict(color="steelblue", width=2)
        ))

    fig.update_layout(
        template="plotly_dark",
        xaxis=dict(title="Discharge Power (mW)", rangemode="tozero"),
        yaxis=dict(title="Total Energy (mWh)",   rangemode="tozero"),
        legend=dict(font=dict(size=10)),
        margin=dict(l=50, r=20, t=30, b=50),
    )
    return fig


def tbl_summary(records: list) -> list:
    rows = []
    for r in records:
        rows.append({
            "Discharge Rate":  f'{r["discharge_mA"]:.0f} mA',
            "Energy (mWh)":    f'{r["energy_mWh"]:.3f}',
            "Avg Power (mW)":  f'{r["power_mW"]:.2f}',
            "Max Voltage (V)": f'{r["max_voltage"]:.4f}',
        })
    return rows


# ── Layout ────────────────────────────────────────────────────────────────────

layout = html.Div([
    dcc.Store(id="batt-records-store"),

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
        dbc.Tab(label="Capacity Curves",  tab_id="cap"),
        dbc.Tab(label="Voltage vs Time",  tab_id="vt"),
        dbc.Tab(label="Energy vs Power",  tab_id="ep"),
        dbc.Tab(label="Summary Table",    tab_id="tbl"),
    ], id="batt-tabs", active_tab="cap", className="mb-3"),

    html.Div(id="batt-tab-content"),
], className="p-3")


# ── Callbacks ─────────────────────────────────────────────────────────────────

@callback(
    Output("batt-records-store", "data"),
    Output("batt-status", "children"),
    Input("batt-load-btn", "n_clicks"),
    State("batt-group-dropdown", "value"),
    prevent_initial_call=True,
)
def load_data(n_clicks, group_name):
    if not group_name:
        return [], "No battery selected."
    try:
        records = load_battery_group(group_name)
        if not records:
            return [], "⚠️ No data loaded — check URL access and column names."

        # Serialise DataFrames for dcc.Store
        serialised = []
        for r in records:
            serialised.append({
                "battery":      r["battery"],
                "label":        r["label"],
                "discharge_mA": r["discharge_mA"],
                "df_charge":    r["df_charge"].to_json(orient="split"),
                "df_discharge": r["df_discharge"].to_json(orient="split"),
                "energy_mWh":   r["energy_mWh"],
                "max_voltage":  r["max_voltage"],
                "power_mW":     r["power_mW"],
                "time_col":     r["time_col"],
                "volt_col":     r["volt_col"],
                "current_col":  r["current_col"],
            })
        return serialised, f"✅ Loaded {len(records)} discharge rates for {group_name}."
    except Exception as e:
        return [], f"❌ Error: {e}"


@callback(
    Output("batt-tab-content", "children"),
    Input("batt-tabs", "active_tab"),
    Input("batt-records-store", "data"),
    prevent_initial_call=True,
)
def render_tab(active_tab, store_data):
    if not store_data:
        return dbc.Alert("Click 'Load / Refresh Data' to fetch battery data.", color="secondary")

    # Deserialise
    records = []
    for s in store_data:
        records.append({
            "battery":      s["battery"],
            "label":        s["label"],
            "discharge_mA": s["discharge_mA"],
            "df_charge":    pd.read_json(io.StringIO(s["df_charge"]),    orient="split"),
            "df_discharge": pd.read_json(io.StringIO(s["df_discharge"]), orient="split"),
            "energy_mWh":   s["energy_mWh"],
            "max_voltage":  s["max_voltage"],
            "power_mW":     s["power_mW"],
            "time_col":     s["time_col"],
            "volt_col":     s["volt_col"],
            "current_col":  s["current_col"],
        })

    if active_tab == "cap":
        return dcc.Graph(figure=fig_capacity(records),     style={"height": "500px"})
    elif active_tab == "vt":
        return dcc.Graph(figure=fig_voltage_time(records), style={"height": "500px"})
    elif active_tab == "ep":
        return dcc.Graph(figure=fig_energy_power(records), style={"height": "500px"})
    elif active_tab == "tbl":
        rows = tbl_summary(records)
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
