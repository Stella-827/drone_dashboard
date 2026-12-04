"""
Battery Characterization Page — clean rebuild
Follows Kyle & Jose Battery Characterization V1 Colab exactly.

Data source: Google Sheets CSV URLs fetched at runtime by the Dash server
(runs locally on the user's machine, so Google Sheets is reachable).

Column detection matches the Colab's find_col() helper:
  time  → "time/s"
  volt  → "Ewe/V"
  curr  → "<I>/mA"

Graphs:
  Tab 1 – Capacity Curves   : V vs Q (mAh), one colour per discharge rate
  Tab 2 – Voltage vs Time   : V vs t (s zeroed), discharge only
  Tab 3 – Energy vs Power   : scatter + linear fit  E = m·P + b
  Tab 4 – Summary Table     : one row per run
"""

import io, re
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests

import dash
from dash import dcc, html, Input, Output, State, callback
import dash_bootstrap_components as dbc

dash.register_page(__name__, path="/battery", name="Battery", title="Battery Characterization")

# ── Battery catalogue ─────────────────────────────────────────────────────────
# Key: "Display label"  →  Google Sheets CSV URL
# Groups with the same prefix before the last space+number become one battery.
BATTERY_URLS: dict[str, str] = {
    "Powerstream 300mg 100mA": (
        "https://docs.google.com/spreadsheets/d/e/"
        "2PACX-1vT-ePNOrienMhNPNm-EMpMeQcIlcHRQ5JliV74yGICxAw_yUmN227IheSb1N7X4fMOVN6Hi0_CqVktP"
        "/pub?gid=801839912&single=true&output=csv"
    ),
    "Powerstream 300mg 150mA": (
        "https://docs.google.com/spreadsheets/d/e/"
        "2PACX-1vRPGghzzrQr23vE295LtwRCLz1ozj3yrdxVM3bKTjgSwbW-MYmsd82W3JTs9XWigMKrSz9DF7IFsE8h"
        "/pub?gid=838611397&single=true&output=csv"
    ),
    "Powerstream 300mg 200mA": (
        "https://docs.google.com/spreadsheets/d/e/"
        "2PACX-1vSMYZUD4EVdGIcXvzNzcI-6OKJ8RB40laGtZmxvKvFwQXMJQ_N2Vk3wX8aK728xtVOyPLU1y0NPc4RK"
        "/pub?gid=312038024&single=true&output=csv"
    ),
}

# Colours — one per discharge rate, consistent across all tabs
COLORS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]

NOMINAL_V = 3.7  # V, used for power estimate fallback


# ── Data helpers (mirror Colab logic) ─────────────────────────────────────────

def _find_col(df: pd.DataFrame, candidates: list[str]) -> str:
    lower_map = {c.lower().strip(): c for c in df.columns}
    for cand in candidates:
        key = cand.lower().strip()
        if key in lower_map:
            return lower_map[key]
    for c in df.columns:
        c_low = c.lower().strip()
        if any(cand.lower().strip() in c_low for cand in candidates):
            return c
    raise ValueError(f"Column not found, tried: {candidates}")


def _segment_capacity_mAh(df: pd.DataFrame, time_col: str, current_col: str) -> np.ndarray:
    """Integrate |I| over time to get cumulative capacity in mAh (Colab logic)."""
    t = pd.to_numeric(df[time_col], errors="coerce").values
    I = pd.to_numeric(df[current_col], errors="coerce").abs().values
    dt = np.diff(t, prepend=t[0])
    Q  = np.cumsum(I * dt / 3600)   # mA · s → mAh
    return Q


def _smooth(series: pd.Series, window: int = 25) -> np.ndarray:
    """Light rolling-mean smooth matching Colab's smooth_series()."""
    s = pd.to_numeric(series, errors="coerce")
    return s.rolling(window, center=True, min_periods=1).mean().values


def fetch_and_parse(label: str, url: str) -> dict | None:
    """
    Download one Google Sheets CSV, detect columns, split into charge /
    discharge segments by sign of <I>/mA, compute E_mWh & P_mW.
    Returns a record dict or None on failure.
    """
    # Parse discharge current from label (last token ending in mA)
    m = re.search(r"(\d+\.?\d*)\s*mA$", label, re.IGNORECASE)
    if not m:
        return None
    discharge_mA = float(m.group(1))
    battery_name = label[: m.start()].strip()

    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        df = pd.read_csv(io.BytesIO(resp.content))
    except Exception as e:
        return {"error": str(e), "label": label, "battery": battery_name,
                "discharge_mA": discharge_mA}

    try:
        time_col    = _find_col(df, ["time/s", "time"])
        volt_col    = _find_col(df, ["Ewe/V", "Voltage/V", "Voltage", "Cell voltage / V"])
        current_col = _find_col(df, ["<I>/mA", "I/mA", "control/mA", "Current/mA"])
    except ValueError as e:
        return {"error": str(e), "label": label, "battery": battery_name,
                "discharge_mA": discharge_mA}

    df[time_col]    = pd.to_numeric(df[time_col],    errors="coerce")
    df[volt_col]    = pd.to_numeric(df[volt_col],    errors="coerce")
    df[current_col] = pd.to_numeric(df[current_col], errors="coerce")
    df = df.dropna(subset=[time_col, volt_col, current_col]).reset_index(drop=True)

    # Split by current sign: negative = discharge, positive = charge
    # (BioLogic convention: discharge current is negative in <I>/mA)
    dis_mask = df[current_col] < -0.5   # threshold to ignore noise
    chg_mask = df[current_col] >  0.5

    df_dis = df[dis_mask].copy().reset_index(drop=True)
    df_chg = df[chg_mask].copy().reset_index(drop=True)

    if df_dis.empty:
        # Fallback: some files store discharge as positive current
        dis_mask = df[current_col] > 0.5
        chg_mask = df[current_col] < -0.5
        df_dis = df[dis_mask].copy().reset_index(drop=True)
        df_chg = df[chg_mask].copy().reset_index(drop=True)

    # Keep only the longest continuous discharge segment
    if not df_dis.empty:
        df_dis["_seg"] = (df_dis.index.to_series().diff() > 5).cumsum()
        longest = df_dis.groupby("_seg").size().idxmax()
        df_dis = df_dis[df_dis["_seg"] == longest].drop(columns=["_seg"]).reset_index(drop=True)

    # --- Capacity (mAh) ---
    Q_dis = _segment_capacity_mAh(df_dis, time_col, current_col) if not df_dis.empty else np.array([])
    Q_chg = _segment_capacity_mAh(df_chg, time_col, current_col) if not df_chg.empty else np.array([])

    # --- Energy (mWh) via trapezoid: E = ∫V·dQ ---
    if len(Q_dis) > 1 and not df_dis.empty:
        V_dis = pd.to_numeric(df_dis[volt_col], errors="coerce").values[:len(Q_dis)]
        E_mWh = float(abs(np.trapezoid(V_dis, Q_dis)))
    else:
        E_mWh = 0.0

    # --- Discharge power (mW) = E / t ---
    if not df_dis.empty and len(df_dis) > 1:
        t_dis = pd.to_numeric(df_dis[time_col], errors="coerce")
        t_h   = (t_dis.iloc[-1] - t_dis.iloc[0]) / 3600
        P_mW  = E_mWh / t_h if t_h > 0 else discharge_mA * NOMINAL_V
    else:
        P_mW = discharge_mA * NOMINAL_V

    max_voltage = float(df_chg[volt_col].max()) if not df_chg.empty else 0.0

    return {
        "label":        label,
        "battery":      battery_name,
        "discharge_mA": discharge_mA,
        "df_dis":       df_dis,
        "df_chg":       df_chg,
        "df_full":      df,
        "time_col":     time_col,
        "volt_col":     volt_col,
        "current_col":  current_col,
        "Q_dis":        Q_dis,
        "Q_chg":        Q_chg,
        "energy_mWh":   E_mWh,
        "power_mW":     P_mW,
        "max_voltage":  max_voltage,
        "error":        None,
    }


def load_battery_group(urls: dict[str, str]) -> tuple[list[dict], list[str]]:
    """Fetch all URLs, return (records, error_messages)."""
    records = []
    errors  = []
    for label, url in urls.items():
        rec = fetch_and_parse(label, url)
        if rec is None:
            errors.append(f"Could not parse label: {label}")
        elif rec.get("error"):
            errors.append(f"{label}: {rec['error']}")
        else:
            records.append(rec)
    records.sort(key=lambda r: r["discharge_mA"])
    return records, errors


# ── Chart builders ─────────────────────────────────────────────────────────────

def fig_capacity(records: list[dict]) -> go.Figure:
    """Voltage vs Capacity — solid=discharge, dashed=charge (Colab Step 3)."""
    fig = go.Figure()
    for i, r in enumerate(records):
        c     = COLORS[i % len(COLORS)]
        I_dis = r["discharge_mA"]

        # Discharge
        if not r["df_dis"].empty:
            Q = r["Q_dis"]
            V = _smooth(r["df_dis"][r["volt_col"]], 25)
            n = min(len(Q), len(V))
            fig.add_trace(go.Scatter(
                x=Q[:n], y=V[:n], mode="lines",
                name=f"Discharge @ {I_dis:.0f} mA",
                line=dict(color=c, width=2)))

        # Charge
        if not r["df_chg"].empty:
            Q = r["Q_chg"]
            V = _smooth(r["df_chg"][r["volt_col"]], 25)
            n = min(len(Q), len(V))
            fig.add_trace(go.Scatter(
                x=Q[:n], y=V[:n], mode="lines",
                name=f"Charge (cut @ {Q.max():.2f} mAh)" if len(Q) else "Charge",
                line=dict(color=c, width=2, dash="dash")))

    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
        title=f"{records[0]['battery']} — Charge & Discharge Curves" if records else "",
        xaxis_title="Capacity (mAh)", yaxis_title="Voltage (V)",
        legend=dict(orientation="v", x=1.01),
        margin=dict(l=60, r=10, t=50, b=50))
    return fig


def fig_voltage_time(records: list[dict]) -> go.Figure:
    """Voltage vs Time (zeroed, discharge only) — Colab Step 4."""
    fig = go.Figure()
    for i, r in enumerate(records):
        c     = COLORS[i % len(COLORS)]
        I_dis = r["discharge_mA"]
        if r["df_dis"].empty:
            continue
        t = pd.to_numeric(r["df_dis"][r["time_col"]], errors="coerce")
        t = t - t.iloc[0]       # zero the time axis (Colab does this)
        V = _smooth(r["df_dis"][r["volt_col"]], 25)
        n = min(len(t), len(V))
        fig.add_trace(go.Scatter(
            x=t.values[:n], y=V[:n], mode="lines",
            name=f"Discharge @ {I_dis:.0f} mA",
            line=dict(color=c, width=2)))

    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
        title=f"{records[0]['battery']} — Voltage vs. Time" if records else "",
        xaxis_title="Time (s)", yaxis_title="Voltage (V)",
        legend=dict(orientation="v", x=1.01),
        margin=dict(l=60, r=10, t=50, b=50))
    return fig


def fig_energy_power(records: list[dict]) -> go.Figure:
    """Energy vs Discharge Power with linear fit E = m·P + b — Colab Step 5."""
    fig = go.Figure()
    if not records:
        return fig

    P_arr = np.array([r["power_mW"]   for r in records])
    E_arr = np.array([r["energy_mWh"] for r in records])
    lbls  = [f"{r['discharge_mA']:.0f} mA" for r in records]

    # Scatter points with labels
    fig.add_trace(go.Scatter(
        x=P_arr, y=E_arr, mode="markers+text",
        text=lbls, textposition="top right",
        marker=dict(size=11, color="darkorange"),
        name="Measured data"))

    # Annotate each point with (P, E)
    for px, ey, lbl in zip(P_arr, E_arr, lbls):
        fig.add_annotation(
            x=px, y=ey,
            text=f"({px:.0f} mW, {ey:.1f} mWh)<br>{lbl}",
            xanchor="left", yanchor="bottom",
            xshift=8, yshift=4,
            showarrow=False,
            font=dict(size=10, color="#ccc"))

    # Linear fit
    if len(P_arr) >= 2:
        coeffs  = np.polyfit(P_arr, E_arr, 1)
        m, b    = coeffs
        E_pred  = np.polyval(coeffs, P_arr)
        ss_res  = np.sum((E_arr - E_pred) ** 2)
        ss_tot  = np.sum((E_arr - E_arr.mean()) ** 2)
        R2      = 1 - ss_res / ss_tot if ss_tot else 0.0
        P_fit   = np.linspace(0, P_arr.max() * 1.3, 300)
        E_fit   = m * P_fit + b
        label   = f"E = {m:.3f}·P + {b:.1f},  R²={R2:.3f}"
        fig.add_trace(go.Scatter(
            x=P_fit, y=E_fit, mode="lines",
            name=label,
            line=dict(color="steelblue", width=2)))

    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
        title=f"{records[0]['battery']} — Energy vs. Discharge Power" if records else "",
        xaxis_title="Discharge Power (mW)", yaxis_title="Total Energy (mWh)",
        xaxis=dict(rangemode="tozero"), yaxis=dict(rangemode="tozero"),
        legend=dict(orientation="v", x=1.01),
        margin=dict(l=60, r=10, t=50, b=50))
    return fig


def tbl_summary(records: list[dict]) -> dbc.Table:
    """Summary table — one row per discharge rate."""
    if not records:
        return html.Div("No data.")

    P_arr = np.array([r["power_mW"]   for r in records])
    E_arr = np.array([r["energy_mWh"] for r in records])

    # Fit for the equation string
    eq_str = "—"
    if len(records) >= 2:
        coeffs = np.polyfit(P_arr, E_arr, 1)
        m, b   = coeffs
        E_pred = np.polyval(coeffs, P_arr)
        ss_res = np.sum((E_arr - E_pred) ** 2)
        ss_tot = np.sum((E_arr - E_arr.mean()) ** 2)
        R2     = 1 - ss_res / ss_tot if ss_tot else 0.0
        eq_str = f"E = {m:.3f}·P + {b:.1f}  (R²={R2:.3f})"

    rows = []
    for r in records:
        rows.append({
            "Battery":        r["battery"],
            "Discharge (mA)": f"{r['discharge_mA']:.0f}",
            "Energy (mWh)":   f"{r['energy_mWh']:.2f}",
            "Power (mW)":     f"{r['power_mW']:.1f}",
            "Max Charge V":   f"{r['max_voltage']:.4f}" if r["max_voltage"] else "—",
            "Fit":            eq_str,
        })

    return dbc.Table(
        [html.Thead(html.Tr([html.Th(k) for k in rows[0]]))] +
        [html.Tbody([html.Tr([html.Td(row[k]) for k in row]) for row in rows])],
        striped=True, bordered=True, hover=True, size="sm", className="text-white mt-2")


# ── Layout ────────────────────────────────────────────────────────────────────

# Build the dropdown options from the catalogue
# Group labels by battery name so the dropdown shows unique battery names
_bat_names = sorted({re.sub(r'\s+\d+\.?\d*\s*mA$', '', k, flags=re.IGNORECASE).strip()
                     for k in BATTERY_URLS})

layout = dbc.Container(fluid=True, children=[
    dcc.Store(id="bat-records-store", data=None),

    html.H3("🔋 Battery Characterization", className="mb-4 mt-2 text-info"),

    dbc.Row([
        # ── Left panel ────────────────────────────────────────────────────
        dbc.Col([
            dbc.Card([
                dbc.CardHeader("Saved Batteries"),
                dbc.CardBody([
                    dcc.Dropdown(
                        id="bat-dropdown",
                        options=[{"label": n, "value": n} for n in _bat_names],
                        value=_bat_names[0] if _bat_names else None,
                        clearable=False,
                        style={"backgroundColor": "#2d2d2d", "color": "#fff"},
                    ),
                    html.Div(id="bat-load-status", className="small mt-2 text-muted"),
                ]),
            ], className="mb-3"),
        ], md=3),

        # ── Right panel ───────────────────────────────────────────────────
        dbc.Col([
            dbc.Spinner(
                dbc.Tabs([
                    dbc.Tab(dcc.Graph(id="bat-cap-fig",
                                     config={"displayModeBar": False},
                                     style={"height": "500px"}),
                            label="Capacity Curves"),
                    dbc.Tab(dcc.Graph(id="bat-time-fig",
                                     config={"displayModeBar": False},
                                     style={"height": "500px"}),
                            label="Voltage vs Time"),
                    dbc.Tab(dcc.Graph(id="bat-energy-fig",
                                     config={"displayModeBar": False},
                                     style={"height": "500px"}),
                            label="Energy vs Power"),
                    dbc.Tab(html.Div(id="bat-summary-tbl", className="mt-2"),
                            label="Summary Table"),
                ]),
                color="info",
            ),
        ], md=9),
    ]),
])


# ── Callback — load data and render all tabs ──────────────────────────────────

@callback(
    Output("bat-records-store", "data"),
    Output("bat-load-status",   "children"),
    Input("bat-dropdown",       "value"),
)
def load_battery(bat_name: str):
    if not bat_name:
        return None, "No battery selected."

    # Find all URLs whose label starts with this battery name
    matching = {lbl: url for lbl, url in BATTERY_URLS.items()
                if lbl.startswith(bat_name)}
    if not matching:
        return None, f"No data found for '{bat_name}'."

    records, errors = load_battery_group(matching)

    # Serialise only what we need (DataFrames → JSON)
    serial = []
    for r in records:
        serial.append({
            "label":        r["label"],
            "battery":      r["battery"],
            "discharge_mA": r["discharge_mA"],
            "energy_mWh":   r["energy_mWh"],
            "power_mW":     r["power_mW"],
            "max_voltage":  r["max_voltage"],
            "time_col":     r["time_col"],
            "volt_col":     r["volt_col"],
            "current_col":  r["current_col"],
            "df_dis_json":  r["df_dis"].to_json(orient="split"),
            "df_chg_json":  r["df_chg"].to_json(orient="split"),
            "Q_dis":        r["Q_dis"].tolist(),
            "Q_chg":        r["Q_chg"].tolist(),
        })

    n     = len(records)
    e_msg = f"  ⚠ {len(errors)} failed: {errors[0]}" if errors else ""
    status = f"✓ Loaded {n} discharge rate{'s' if n != 1 else ''}.{e_msg}"
    return serial, status


@callback(
    Output("bat-cap-fig",     "figure"),
    Output("bat-time-fig",    "figure"),
    Output("bat-energy-fig",  "figure"),
    Output("bat-summary-tbl", "children"),
    Input("bat-records-store","data"),
)
def render_charts(serial):
    empty = go.Figure()
    empty.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)")

    if not serial:
        msg = html.Div("Select a battery to load data.", className="text-muted p-3")
        return empty, empty, empty, msg

    # Deserialise
    records = []
    for s in serial:
        df_dis = pd.read_json(io.StringIO(s["df_dis_json"]), orient="split")
        df_chg = pd.read_json(io.StringIO(s["df_chg_json"]), orient="split")
        records.append({
            **s,
            "df_dis": df_dis,
            "df_chg": df_chg,
            "Q_dis":  np.array(s["Q_dis"]),
            "Q_chg":  np.array(s["Q_chg"]),
        })

    return (
        fig_capacity(records),
        fig_voltage_time(records),
        fig_energy_power(records),
        tbl_summary(records),
    )
