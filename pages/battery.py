"""
Battery Characterization Page — Kyle & Jose Battery Characterization V1

Store format per battery name:
  store[bat_name] = {
    "source":   "file" | "manual",
    "selected": bool,
    "runs": [{discharge_mA, charge_mA, energy_mWh, max_voltage, m, b, _csv_b64, _fname}, ...]
  }

Rules:
  - file batteries: deletable, NOT editable
  - manual batteries: deletable AND editable
  - all batteries: selectable / deselectable via checkboxes
  - newly added batteries: auto-selected
  - graphs update whenever store changes (selection, add, delete, edit)
"""

import base64, io
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px

import dash
from dash import dcc, html, Input, Output, State, callback, ctx, ALL
import dash_bootstrap_components as dbc

from data_engine import (
    load_all_batteries, fit_battery_energy_model, NOMINAL_V,
)

dash.register_page(__name__, path="/battery", name="Battery", title="Battery Characterization")

COLORS = px.colors.qualitative.Plotly


# ── Store helpers ─────────────────────────────────────────────────────────────

def _build_initial_store() -> dict:
    batteries = load_all_batteries()
    store: dict[str, dict] = {}
    for bat_name, runs in batteries.items():
        fit = fit_battery_energy_model(runs)
        run_list = []
        for r in runs:
            # Encode reconstructed CSV for file-based batteries
            raw_b64 = None
            try:
                buf = io.BytesIO()
                r["df_full"].to_csv(buf, index=False)
                raw_b64 = base64.b64encode(buf.getvalue()).decode()
            except Exception:
                pass
            run_list.append({
                "discharge_mA": r["discharge_mA"],
                "charge_mA":    r["charge_mA"],
                "energy_mWh":   r["energy_mWh"],
                "max_voltage":  r["max_voltage"],
                "m":            fit["m"],
                "b":            fit["b"],
                "_csv_b64":     raw_b64,
                "_fname":       r.get("source_file", ""),
            })
        store[bat_name] = {"source": "file", "selected": True, "runs": run_list}
    return store


def _get_selected(store: dict) -> list[str]:
    return sorted(n for n, v in store.items() if v.get("selected", True))


def _reconstruct_df(run: dict):
    b64 = run.get("_csv_b64")
    if not b64:
        return None
    try:
        df = pd.read_csv(io.BytesIO(base64.b64decode(b64)))
        return df[df["ox/red"] == 1], df[df["ox/red"] == 0], df
    except Exception:
        return None


# ── Chart builders ─────────────────────────────────────────────────────────────

def build_capacity_fig(store, selected):
    fig = go.Figure()
    ci  = 0
    for bat_name in selected:
        for run in store.get(bat_name, {}).get("runs", []):
            dfs = _reconstruct_df(run)
            if not dfs:
                continue
            df_chg, df_dis, _ = dfs
            c = COLORS[ci % len(COLORS)]; ci += 1
            fig.add_trace(go.Scatter(
                x=df_dis["Q discharge/mA.h"], y=df_dis["Ewe/V"],
                name=f"{bat_name} – Discharge @ {run['discharge_mA']:.0f} mA",
                line=dict(color=c, width=2)))
            if not df_chg.empty:
                fig.add_trace(go.Scatter(
                    x=df_chg["Q charge/mA.h"], y=df_chg["Ewe/V"],
                    name=f"{bat_name} – Charge @ {run['charge_mA']:.0f} mA",
                    line=dict(color=c, width=2, dash="dash")))
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
        title="Voltage vs. Capacity  (file-based batteries only)",
        xaxis_title="Capacity (mAh)", yaxis_title="Voltage (V)",
        legend=dict(orientation="v", x=1.01), margin=dict(l=50,r=10,t=50,b=50))
    if not fig.data:
        fig.add_annotation(text="No file-based batteries selected",
                           xref="paper", yref="paper", x=0.5, y=0.5,
                           showarrow=False, font=dict(color="#aaa", size=14))
    return fig


def build_time_fig(store, selected):
    fig = go.Figure()
    ci  = 0
    for bat_name in selected:
        for run in store.get(bat_name, {}).get("runs", []):
            dfs = _reconstruct_df(run)
            if not dfs:
                continue
            _, _, df = dfs
            c = COLORS[ci % len(COLORS)]; ci += 1
            t = df["time/s"] / 3600
            fig.add_trace(go.Scatter(
                x=t[df["ox/red"]==0], y=df["Ewe/V"][df["ox/red"]==0],
                name=f"{bat_name} – Discharge @ {run['discharge_mA']:.0f} mA",
                line=dict(color=c, width=2)))
            fig.add_trace(go.Scatter(
                x=t[df["ox/red"]==1], y=df["Ewe/V"][df["ox/red"]==1],
                name=f"{bat_name} – Charge @ {run['charge_mA']:.0f} mA",
                line=dict(color=c, width=2, dash="dash")))
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
        title="Voltage vs. Time  (file-based batteries only)",
        xaxis_title="Time (hours)", yaxis_title="Voltage (V)",
        legend=dict(orientation="v", x=1.01), margin=dict(l=50,r=10,t=50,b=50))
    if not fig.data:
        fig.add_annotation(text="No file-based batteries selected",
                           xref="paper", yref="paper", x=0.5, y=0.5,
                           showarrow=False, font=dict(color="#aaa", size=14))
    return fig


def build_energy_fig(store, selected):
    fig = go.Figure()
    ci  = 0
    for bat_name in selected:
        entry  = store.get(bat_name, {})
        runs   = entry.get("runs", [])
        if not runs:
            continue
        c      = COLORS[ci % len(COLORS)]; ci += 1
        source = entry.get("source", "file")
        sym    = "circle" if source == "file" else "star"
        P_arr  = np.array([r["discharge_mA"] * NOMINAL_V for r in runs])
        E_arr  = np.array([r["energy_mWh"]              for r in runs])

        fig.add_trace(go.Scatter(
            x=P_arr, y=E_arr, mode="markers+text",
            text=[f"{r['discharge_mA']:.0f} mA" for r in runs],
            textposition="top right",
            marker=dict(size=10, color=c, symbol=sym),
            name=f"{bat_name} ({'file' if source=='file' else 'manual'})"))

        if len(P_arr) >= 2:
            fit   = fit_battery_energy_model([
                {"discharge_mA": r["discharge_mA"], "energy_mWh": r["energy_mWh"]}
                for r in runs])
            m, b  = fit["m"], fit["b"]
            label = f"{bat_name}: {fit['eq_str']}"
        else:
            m = float(runs[0].get("m", 0))
            b = float(runs[0].get("b", 0))
            if m == 0 and b == 0:
                continue
            label = f"{bat_name}: E = {m:.4f}·P + {b:.2f}"

        P_max = max(float(P_arr.max()) * 1.5, 500.0)
        P_fit = np.linspace(0, P_max, 300)
        E_fit = m * P_fit + b
        mask  = E_fit > 0
        fig.add_trace(go.Scatter(
            x=P_fit[mask], y=E_fit[mask], mode="lines",
            name=label, line=dict(color=c, width=2, dash="dot")))

    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
        title="Total Energy vs. Discharge Power  (E = m·P + b)",
        xaxis_title="Discharge Power P (mW)", yaxis_title="Total Energy E (mWh)",
        xaxis=dict(rangemode="tozero"), yaxis=dict(rangemode="tozero"),
        legend=dict(orientation="v", x=1.01), margin=dict(l=50,r=10,t=50,b=50))
    return fig


def build_summary_table(store, selected):
    rows = []
    for bat_name in selected:
        entry = store.get(bat_name, {})
        runs  = entry.get("runs", [])
        if not runs:
            continue
        fit = fit_battery_energy_model([
            {"discharge_mA": r["discharge_mA"], "energy_mWh": r["energy_mWh"]}
            for r in runs])
        for r in sorted(runs, key=lambda x: x["discharge_mA"]):
            rows.append({
                "Battery":        bat_name,
                "Source":         entry.get("source", "manual"),
                "Discharge (mA)": f"{r['discharge_mA']:.0f}",
                "Charge (mA)":    f"{r['charge_mA']:.0f}",
                "Energy (mWh)":   f"{r['energy_mWh']:.2f}",
                "Max V":          f"{r['max_voltage']:.4f}" if r['max_voltage'] else "—",
                "Fit":            fit["eq_str"],
            })
    if not rows:
        return html.Div("No batteries selected.")
    return dbc.Table(
        [html.Thead(html.Tr([html.Th(k) for k in rows[0]]))] +
        [html.Tbody([html.Tr([html.Td(r[k]) for k in r]) for r in rows])],
        striped=True, bordered=True, hover=True, size="sm", className="text-white")


def _list_ui(store):
    if not store:
        return html.Div("No batteries saved yet.", className="text-muted small")
    items = []
    for bat_name in sorted(store):
        entry  = store[bat_name]
        source = entry.get("source", "manual")
        sel    = entry.get("selected", True)
        runs   = entry.get("runs", [])
        tag    = "📄" if source == "file" else "🖊"
        rates  = " · ".join(
            f"{r['discharge_mA']:.0f}mA"
            for r in sorted(runs, key=lambda x: x["discharge_mA"]))

        btns = [dbc.Button("✕", id={"type": "bat-del-btn", "index": bat_name},
                           color="danger", size="sm", className="py-0 px-2 ms-1")]
        if source == "manual":
            btns.insert(0, dbc.Button(
                "✎", id={"type": "bat-edit-btn", "index": bat_name},
                color="secondary", size="sm", className="py-0 px-2"))

        items.append(dbc.ListGroupItem(
            dbc.Row([
                dbc.Col(dbc.Checkbox(
                    id={"type": "bat-sel-chk", "index": bat_name}, value=sel,
                    label=html.Span([
                        html.Strong(f"{tag} {bat_name}"),
                        html.Br(),
                        html.Span(rates, className="small text-muted"),
                    ]), className="mb-0"), width=8),
                dbc.Col(html.Div(btns, className="d-flex justify-content-end"), width=4),
            ], align="center", className="g-0"),
            className="bg-transparent border-secondary text-white py-1",
        ))
    return dbc.ListGroup(items, flush=True)


# ── Layout ────────────────────────────────────────────────────────────────────

layout = dbc.Container(fluid=True, children=[
    dcc.Store(id="bat-store",        data=None),
    dcc.Store(id="bat-init-trigger", data=0),
    dcc.Store(id="bat-edit-name",    data=None),

    html.H3("🔋 Battery Characterization", className="mb-4 mt-2 text-info"),

    dbc.Row([
        dbc.Col([
            dbc.Accordion([
                dbc.AccordionItem(title="➕  Add / Edit Battery", children=[
                    dbc.Alert(id="bat-edit-alert", color="info",
                              is_open=False, className="small py-1 mb-2"),

                    dbc.Label("Battery Name", className="small mb-0"),
                    dbc.Input(id="bat-name", placeholder="e.g. MyBattery 500mg",
                              size="sm", className="mb-2"),
                    dbc.Label("Mass (mg)  [optional]", className="small mb-0"),
                    dbc.Input(id="bat-mass", type="number",
                              placeholder="e.g. 500", size="sm", className="mb-2"),
                    dbc.Label("Discharge Current (mA)", className="small mb-0"),
                    dbc.Input(id="bat-dis-mA", type="number",
                              placeholder="e.g. 300", size="sm", className="mb-2"),
                    dbc.Label("Charge Current (mA)", className="small mb-0"),
                    dbc.Input(id="bat-chg-mA", type="number",
                              placeholder="e.g. 5", size="sm", className="mb-2"),
                    dbc.Label("Total Energy (mWh)", className="small mb-0"),
                    dbc.Input(id="bat-energy", type="number",
                              placeholder="e.g. 28.3", size="sm", className="mb-2"),
                    dbc.Label("Max Charge Voltage (V)  [optional]", className="small mb-0"),
                    dbc.Input(id="bat-maxV", type="number",
                              placeholder="e.g. 4.2", size="sm", className="mb-2"),

                    html.Hr(className="border-secondary my-2"),
                    html.P("Optional: pre-fitted model  E = m·P + b",
                           className="small text-muted mb-1"),
                    dbc.Label("m (slope, mWh/mW)", className="small mb-0"),
                    dbc.Input(id="bat-m", type="number",
                              placeholder="e.g. -0.042", size="sm", className="mb-2"),
                    dbc.Label("b (intercept, mWh)", className="small mb-0"),
                    dbc.Input(id="bat-b", type="number",
                              placeholder="e.g. 54.0", size="sm", className="mb-2"),

                    dbc.Row([
                        dbc.Col(dbc.Button("Save", id="bat-save-btn",
                                           color="success", size="sm",
                                           className="w-100"), width=6),
                        dbc.Col(dbc.Button("Clear", id="bat-clear-btn",
                                           color="secondary", size="sm",
                                           className="w-100"), width=6),
                    ], className="mt-2 g-1"),
                    html.Div(id="bat-save-status", className="small mt-2"),
                ]),
            ], start_collapsed=True, className="mb-3", id="bat-accordion"),

            dbc.Card([
                dbc.CardHeader(dbc.Row([
                    dbc.Col("Saved Batteries  (📄 file · 🖊 manual)", width=8),
                    dbc.Col(dbc.ButtonGroup([
                        dbc.Button("All",  id="bat-select-all",
                                   color="outline-light", size="sm", className="py-0"),
                        dbc.Button("None", id="bat-select-none",
                                   color="outline-light", size="sm", className="py-0"),
                    ]), width=4, className="text-end"),
                ], align="center", className="g-0")),
                dbc.CardBody(
                    html.Div(id="bat-list-ui",
                             style={"maxHeight": "420px", "overflowY": "auto"})),
            ]),
        ], md=3),

        dbc.Col([
            dbc.Tabs([
                dbc.Tab(dcc.Graph(id="bat-cap-fig",    config={"displayModeBar": False}),
                        label="Capacity Curves"),
                dbc.Tab(dcc.Graph(id="bat-time-fig",   config={"displayModeBar": False}),
                        label="Voltage vs Time"),
                dbc.Tab(dcc.Graph(id="bat-energy-fig", config={"displayModeBar": False}),
                        label="Energy vs Power"),
                dbc.Tab(html.Div(id="bat-summary-table", className="mt-3"),
                        label="Summary Table"),
            ]),
        ], md=9),
    ]),
])


# ── Init ──────────────────────────────────────────────────────────────────────
@callback(
    Output("bat-store", "data", allow_duplicate=True),
    Input("bat-init-trigger", "data"),
    State("bat-store", "data"),
    prevent_initial_call='initial_duplicate',
)
def init_store(_, existing):
    if existing:
        return dash.no_update
    return _build_initial_store()


# ── Save / edit ───────────────────────────────────────────────────────────────
@callback(
    Output("bat-store",       "data",    allow_duplicate=True),
    Output("bat-save-status", "children"),
    Output("bat-edit-name",   "data",    allow_duplicate=True),
    Output("bat-name",        "value"),
    Output("bat-mass",        "value"),
    Output("bat-dis-mA",      "value"),
    Output("bat-chg-mA",      "value"),
    Output("bat-energy",      "value"),
    Output("bat-maxV",        "value"),
    Output("bat-m",           "value"),
    Output("bat-b",           "value"),
    Input("bat-save-btn",  "n_clicks"),
    State("bat-name",      "value"),
    State("bat-mass",      "value"),
    State("bat-dis-mA",    "value"),
    State("bat-chg-mA",    "value"),
    State("bat-energy",    "value"),
    State("bat-maxV",      "value"),
    State("bat-m",         "value"),
    State("bat-b",         "value"),
    State("bat-edit-name", "data"),
    State("bat-store",     "data"),
    prevent_initial_call=True,
)
def save_battery(_, name, mass, dis_mA, chg_mA, energy, maxV, m, b, edit_name, store):
    store = dict(store or {})
    nd    = dash.no_update

    if not name or not name.strip():
        return store, "⚠ Name required.", nd, nd, nd, nd, nd, nd, nd, nd, nd
    if energy is None:
        return store, "⚠ Total energy required.", nd, nd, nd, nd, nd, nd, nd, nd, nd

    name   = name.strip()
    dis_mA = float(dis_mA or 0)

    new_run = {
        "discharge_mA": dis_mA,
        "charge_mA":    float(chg_mA or 0),
        "energy_mWh":   float(energy),
        "max_voltage":  float(maxV or 0),
        "m":            float(m or 0),
        "b":            float(b or energy),
        "_csv_b64":     None,
        "_fname":       "",
    }

    if edit_name and edit_name in store:
        entry = store[edit_name]
        updated = False
        for run in entry["runs"]:
            if abs(run["discharge_mA"] - dis_mA) < 0.5:
                run.update(new_run); updated = True; break
        if not updated:
            entry["runs"].append(new_run)
        entry["runs"].sort(key=lambda r: r["discharge_mA"])
        if name != edit_name:
            store[name] = store.pop(edit_name)
        return store, f"✓ Updated '{name}'", None, "", None, None, None, None, None, None, None

    if name not in store:
        store[name] = {"source": "manual", "selected": True, "runs": []}
    elif store[name]["source"] == "file":
        return (store, f"⚠ '{name}' is a file battery — cannot add manual runs.",
                nd, nd, nd, nd, nd, nd, nd, nd, nd)

    existing_rates = [r["discharge_mA"] for r in store[name]["runs"]]
    if any(abs(r - dis_mA) < 0.5 for r in existing_rates):
        return (store, f"⚠ '{name}' already has a {dis_mA:.0f} mA run. Use ✎ to edit it.",
                nd, nd, nd, nd, nd, nd, nd, nd, nd)

    store[name]["runs"].append(new_run)
    store[name]["runs"].sort(key=lambda r: r["discharge_mA"])
    store[name]["selected"] = True

    return store, f"✓ Saved '{name}' @ {dis_mA:.0f} mA", None, "", None, None, None, None, None, None, None


# ── Clear form ────────────────────────────────────────────────────────────────
@callback(
    Output("bat-edit-name",  "data",    allow_duplicate=True),
    Output("bat-edit-alert", "is_open", allow_duplicate=True),
    Output("bat-name",       "value",   allow_duplicate=True),
    Output("bat-mass",       "value",   allow_duplicate=True),
    Output("bat-dis-mA",     "value",   allow_duplicate=True),
    Output("bat-chg-mA",     "value",   allow_duplicate=True),
    Output("bat-energy",     "value",   allow_duplicate=True),
    Output("bat-maxV",       "value",   allow_duplicate=True),
    Output("bat-m",          "value",   allow_duplicate=True),
    Output("bat-b",          "value",   allow_duplicate=True),
    Input("bat-clear-btn",   "n_clicks"),
    prevent_initial_call=True,
)
def clear_form(_):
    return None, False, "", None, None, None, None, None, None, None


# ── Edit button ───────────────────────────────────────────────────────────────
@callback(
    Output("bat-edit-name",  "data",      allow_duplicate=True),
    Output("bat-edit-alert", "is_open",   allow_duplicate=True),
    Output("bat-edit-alert", "children",  allow_duplicate=True),
    Output("bat-name",       "value",     allow_duplicate=True),
    Output("bat-accordion",  "active_item"),
    Input({"type": "bat-edit-btn", "index": ALL}, "n_clicks"),
    State("bat-store", "data"),
    prevent_initial_call=True,
)
def load_edit(_, store):
    store     = store or {}
    triggered = ctx.triggered_id
    if not triggered or not isinstance(triggered, dict):
        return dash.no_update, False, "", dash.no_update, dash.no_update
    bat_name = triggered["index"]
    if bat_name not in store or store[bat_name]["source"] != "manual":
        return dash.no_update, False, "", dash.no_update, dash.no_update
    return (bat_name, True,
            f"Editing '{bat_name}'. Enter a discharge rate + energy to update or add a run.",
            bat_name, "item-0")


# ── Delete ────────────────────────────────────────────────────────────────────
@callback(
    Output("bat-store", "data", allow_duplicate=True),
    Input({"type": "bat-del-btn", "index": ALL}, "n_clicks"),
    State("bat-store", "data"),
    prevent_initial_call=True,
)
def delete_battery(_, store):
    store = dict(store or {})
    t = ctx.triggered_id
    if t and isinstance(t, dict):
        store.pop(t.get("index", ""), None)
    return store


# ── Individual checkbox toggle ────────────────────────────────────────────────
@callback(
    Output("bat-store", "data", allow_duplicate=True),
    Input({"type": "bat-sel-chk", "index": ALL}, "value"),
    State("bat-store", "data"),
    prevent_initial_call=True,
)
def toggle_selection(values, store):
    store  = dict(store or {})
    inputs = ctx.inputs_list[0]
    for item in inputs:
        name = item["id"]["index"]
        if name in store:
            store[name]["selected"] = bool(item.get("value", False))
    return store


# ── Select All / None ─────────────────────────────────────────────────────────
@callback(
    Output("bat-store", "data", allow_duplicate=True),
    Input("bat-select-all",  "n_clicks"),
    Input("bat-select-none", "n_clicks"),
    State("bat-store", "data"),
    prevent_initial_call=True,
)
def select_all_none(_, __, store):
    store   = dict(store or {})
    trig    = ctx.triggered_id
    new_val = (trig == "bat-select-all")
    for entry in store.values():
        entry["selected"] = new_val
    return store


# ── Refresh list UI ───────────────────────────────────────────────────────────
@callback(
    Output("bat-list-ui", "children"),
    Input("bat-store",    "data"),
)
def refresh_list(store):
    return _list_ui(store or {})


# ── Update charts ─────────────────────────────────────────────────────────────
@callback(
    Output("bat-cap-fig",       "figure"),
    Output("bat-time-fig",      "figure"),
    Output("bat-energy-fig",    "figure"),
    Output("bat-summary-table", "children"),
    Input("bat-store",          "data"),
)
def update_charts(store):
    empty = go.Figure()
    empty.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)")
    store    = store or {}
    selected = _get_selected(store)
    if not selected:
        return empty, empty, empty, html.Div("No batteries selected.")
    return (
        build_capacity_fig(store, selected),
        build_time_fig(store, selected),
        build_energy_fig(store, selected),
        build_summary_table(store, selected),
    )
