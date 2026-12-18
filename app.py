import dash
from dash import dcc, html
import dash_bootstrap_components as dbc

app = dash.Dash(
    __name__,
    use_pages=True,
    external_stylesheets=[dbc.themes.MORPH],
    suppress_callback_exceptions=True,
    title="Drone Flight Optimizer",
)
server = app.server

sidebar = dbc.Nav(
    [
        # ── Brand / logo ──────────────────────────────────────────────────
        html.Div(
            [
                html.Span("✈", style={"fontSize": "1.6rem", "lineHeight": 1}),
                html.Span(
                    "Flight Optimizer",
                    className="ms-2 fw-bold",
                    style={"fontSize": "1rem", "color": "var(--morph-text)"},
                ),
            ],
            className="d-flex align-items-center px-3 py-3 border-bottom",
            style={"borderColor": "var(--morph-shadow-dark)"},
        ),

        # ── Nav links ─────────────────────────────────────────────────────
        dbc.NavLink("🔋  Battery",   href="/battery",   active="exact", className="py-3 px-3"),
        dbc.NavLink("⚙️  Motor",     href="/motor",     active="exact", className="py-3 px-3"),
        dbc.NavLink("💨  Thrust",    href="/thrust",    active="exact", className="py-3 px-3"),
        dbc.NavLink("🚁  Optimizer", href="/optimizer", active="exact", className="py-3 px-3"),
    ],
    vertical=True,
    pills=True,
    style={
        "width":      "210px",
        "minHeight":  "100vh",
        "position":   "fixed",
        "top":        0,
        "left":       0,
        "backgroundColor": "var(--morph-bg)",
        "boxShadow":  "6px 0 20px var(--morph-shadow-dark)",
        "zIndex":     100,
    },
)

app.layout = html.Div(
    [
        sidebar,
        html.Div(
            [dash.page_container],
            style={
                "marginLeft":      "210px",
                "padding":         "1.75rem",
                "backgroundColor": "var(--morph-bg)",
                "minHeight":       "100vh",
            },
        ),
    ],
    style={"backgroundColor": "var(--morph-bg)"},
)

if __name__ == "__main__":
    app.run(debug=True)
