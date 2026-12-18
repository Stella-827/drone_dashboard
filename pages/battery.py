import dash
from dash import dcc, html, Input, Output, State, callback, dash_table, ctx, ALL
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
import plotly.io as pio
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
    "Powerstream 410mg": {
        "Powerstream 410mg 100mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSD_ly1_mhTCpv8AcNZ3pqNDoRGe61kU_WpeslhY5B40wEw6JOQ6OOZO_sLg0qkScWXvX6rysQrXM55/pub?gid=1236337300&single=true&output=csv",
        "Powerstream 410mg 150mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vTQigyE-q0f3A7IFgjBO9HADo6ZjwC6AyBX5oRhlBHCs2DMFsQ6wDyz4L-skDp2d6DDCzUHKajW8xST/pub?gid=522289022&single=true&output=csv",
        "Powerstream 410mg 200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vRrnymbWMOxm6x0s-IbwhZwaAZVAnFJTdV6Sa9yWzF6XpuN3LMzfVKNu2KnZQMHOrxnnXSZtI0PnRik/pub?gid=355477280&single=true&output=csv",
    },
    "Nichicon 575mg": {
        "Nichicon 575mg 360mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vTZeejRZJsqEwCno2C5ssRzWFunpag-SMMkLCu1cdEgmTnzkB_GIpq0yIOoG3mSsGCmz5ToXDhwpb5t/pub?gid=2124325428&single=true&output=csv",
        "Nichicon 575mg 400mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vTzRYkKxFcDRYlFMmVDkicXqZSBsKhwI-wdcTaWZ0P3bpHPjlDDDTnvQpCJgUZbRZeFFZ9qC7j7f_80/pub?gid=937655083&single=true&output=csv",
    },
    "Nichicon 140mg": {
        "Nichicon 140mg 120mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vRcIW1YioRA0J8otkPUs6G5IdKX7aeZmbPEXQc4M2AMZ3KENCJfNeiPnaeuozVN4zcFWvraCo3PYhFQ/pub?gid=1748917932&single=true&output=csv",
        "Nichicon 140mg 150mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vTOLhAEfkZFGbxiMg94TtYh5i0eNhUtvBJ44QyBmvfrZUDuQ4jOxMUGE7IQRcJgqJ7f8gewWUtRF9T2/pub?gid=1504122651&single=true&output=csv",
        "Nichicon 140mg 200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vQ2QBvCUQqG-52n6gS9wGHh8JPgTkRxkwsp0p_hlpKDvfk-t5EZoa_jgzskyrxr3m3JSM63ymXHDY6B/pub?gid=833786190&single=true&output=csv",
    },
    "Noname 600mg": {
        "Noname 600mg 100mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vRaA6xO0ZkQRRXS8V3s3581oE-1l1KtkF431jn1ovA1Q-IvutVXHKPNHB76WJAoSYZN4swFIVU-tenC/pub?gid=100133407&single=true&output=csv",
        "Noname 600mg 150mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vRsUCtr5VgqjNJk9WQeU-n4iurQgJkEb5EdBpvHjtotIikINxe1iv4Tc097dZ6g95h8XYjrbWv3SIVT/pub?gid=2117138865&single=true&output=csv",
        "Noname 600mg 200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vT-8aMI5RGhdupKURR8xFpRnW5J1XXqVdjfTbAKa21D2rmSBt64Tg1lwDpI50eGDU69ETwCB6r5-s76/pub?gid=2003194087&single=true&output=csv",
    },
    "15x10mm 10mAh 1400mg": {
        "15x10mm-10mAH 1400mg 250mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vQQgKyT5_gIJWy92QXPSG8QrF88yMxR3PnzLDKScbkVZXVYRBVh8vBlllef952gUjamXvGt_5zhQFYB/pub?gid=1925251290&single=true&output=csv",
        "15x10mm-10mAH 1400mg 300mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vR753LAoy9WPu4wt5sGvfUKwERddXO7hYWCC3Jbrx08f8bcV7iIyEFV__E2fZaSBhdarD3UoFO7uqNs/pub?gid=1650361623&single=true&output=csv",
        "15x10mm-10mAH 1400mg 350mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vQjw_SIK3MV7-m_5-e156v3YMpbydj_M8s7LllQZHnRhMCUvXM_AtU1_cDewCyHjzK7eAzZ3Gb2n4WR/pub?gid=50237113&single=true&output=csv",
    },
    "Polybattery 1300mg": {
        "Polybattery 1300mg 100mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vQ0_WcxDWZT_yOs3JprL7YB0due7tZv7gWTdP5OXEQd6Q_8tIZmKuOTo6UyqUpOwRVe7_9hIRyuLR4-/pub?gid=1758134255&single=true&output=csv",
        "Polybattery 1300mg 150mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vR753LAoy9WPu4wt5sGvfUKwERddXO7hYWCC3Jbrx08f8bcV7iIyEFV__E2fZaSBhdarD3UoFO7uqNs/pub?gid=1650361623&single=true&output=csv",
        "Polybattery 1300mg 200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vQjw_SIK3MV7-m_5-e156v3YMpbydj_M8s7LllQZHnRhMCUvXM_AtU1_cDewCyHjzK7eAzZ3Gb2n4WR/pub?gid=50237113&single=true&output=csv",
    },
    "Yellow 712mg": {
        "Yellow 712mg 100mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vQUBUUcpZBqgYimKapQz4lJ3iYY8otUvvEu5OuYaFGNbXRUJ_jn9M9YhsZzf7YqwxnvPS0CGR2rfJvX/pub?gid=567502439&single=true&output=csv",
        "Yellow 712mg 150mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vTZoYosjExWv1_q4HFXiZRQz-EoDnRZS9HYW--Mu8aYsguEUPMGs3pG2gu4MHVbro-hlnkqwwIV6icE/pub?gid=1084712300&single=true&output=csv",
        "Yellow 712mg 200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vRd3Ml0IEg0U4h1muOrpvLaQIzBMBakf4PCRVVjOT8CN1-9yY3jY9l-uTSPN1FPu0U_R50bSkOfH9eF/pub?gid=1429413707&single=true&output=csv",
        "Yellow 712mg 250mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vTD1ccZL9-qLJrJx-34GEAxMEcZgOU7OsB1LZNbWmWIx51RX82myXpqh-up8UB5uPZkZHMaw3SRGWTd/pub?gid=1480634715&single=true&output=csv",
        "Yellow 712mg 300mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vTjzQYnX60XNqDqlpB5Li0kMgglKP3vx28NBx4TUOkpwu4LbJuZDUUtXaO7W7k7DQ8SmUylxWO8rmk-/pub?gid=751113903&single=true&output=csv",
    },
    "PowerStream 1300mg": {
        "PowerStream-1300mg 250mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSD_ly1_mhTCpv8AcNZ3pqNDoRGe61kU_WpeslhY5B40wEw6JOQ6OOZO_sLg0qkScWXvX6rysQrXM55/pub?gid=1236337300&single=true&output=csv",
        "PowerStream-1300mg 300mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vTQigyE-q0f3A7IFgjBO9HADo6ZjwC6AyBX5oRhlBHCs2DMFsQ6wDyz4L-skDp2d6DDCzUHKajW8xST/pub?gid=522289022&single=true&output=csv",
        "PowerStream-1300mg 350mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vRrnymbWMOxm6x0s-IbwhZwaAZVAnFJTdV6Sa9yWzF6XpuN3LMzfVKNu2KnZQMHOrxnnXSZtI0PnRik/pub?gid=355477280&single=true&output=csv",
    },
    "PowerStream 15x10mm 1100mg": {
        "PowerStream-15x10mm-1100mg 100mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vQMdkb0gTDt8Vlfgz0JQ9F-sCTXBcmcYPbClSKvic5jTd1HnfS98TTeFqoIRrtXdTzc8VNFOgETJIR3/pub?gid=736049629&single=true&output=csv",
        "PowerStream-15x10mm-1100mg 150mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSoX638xAOUAUSUPC7t3iGx_iFcWouqUHUkp8airELlWW_T_6MRPddKW_mP1XhwICZOxltHZZI8Ky_G/pub?gid=1952703455&single=true&output=csv",
        "PowerStream-15x10mm-1100mg 200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vR3YDQfVCPZKSJ8OZ3qleDJpqGQh-suv3JSQw-EsFfDDnM4M0CeEEYEDaAxOHfMUjHADOkZndIxMWmx/pub?gid=1262850056&single=true&output=csv",
    },
    "4009090 600mg 30mAh": {
        "4009090-600mg-30mAh 200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vT8yMyidp1qb0hnbyQVX7Gz8sxjZu6mI_ILLiN9eXexGhzUq-HWGUP3iGxSf4d7NFb85-T4h2nfcqi7/pub?gid=1270856475&single=true&output=csv",
        "4009090-600mg-30mAh 250mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSUeWhfdg2-3lpLwECx1t1ExqCZ9gmRdCPLTbigAWu0ld_0uULEqAoKaDP6Rv_ouxE09NRoYPl5T6PY/pub?gid=1755309243&single=true&output=csv",
        "4009090-600mg-30mAh 300mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vRdRqCMFNTYTCfE7BScmPNDNM5fRNmauZpyTY8-C5SWokN014JlP0AlaKzg05AGcjRU74FSuD52J72D/pub?gid=502491536&single=true&output=csv",
    },
    "400808 550mg 25mAh": {
        "400808-550mg-25mAh 200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vQsOM1NqVzTqZXXUEtYej_iYeg4drr6wgHr3kfY87kdwbJc98rZNLTWBAyrL9jCLG4tUBCQVz0Jklew/pub?gid=1083428983&single=true&output=csv",
        "400808-550mg-25mAh 300mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vTUcmmZrOfeCus2S9m4Bqbzf0seGsuRxkM0y_AgPsUPruEJd4F4sGJAsy1lEkTIHyBMLcZQYwendhhd/pub?gid=272921877&single=true&output=csv",
    },
    "501010 700mg 35mAh": {
        "501010-700mg-35mAh 200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vQqKyh2Oc_1jDpBlRawOFZvK1zrvOT_64jBr0izxOaD7q7srpDEcQxjt-S-biCRjiH_ZCnDv2GocRog/pub?gid=872085558&single=true&output=csv",
        "501010-700mg-35mAh 250mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vR98QK0LaTj_zz4cMfZlIs90KXDt7j0YSMXWnGv-cnF3lNAC8TNfwv5ypCpc88itfu3wST0tKHy2y-Z/pub?gid=547710534&single=true&output=csv",
        "501010-700mg-35mAh 300mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSOwN-vw_98v6zosJom4yTrxx_25zeP_xy98_XfOZbRvy_D1YbaJmsDaOLXTJ7bNDZdgKe6bIcctq7o/pub?gid=1679914395&single=true&output=csv",
    },
}

# ── Per-battery color palettes (solid for discharge, dashed for charge) ───────
# Each battery gets its own color family so traces stay distinguishable when overlaid.
BATTERY_PALETTES = {
    "Powerstream 300mg":          ["#1f77b4", "#4aa3df", "#7ec8e3"],   # blues
    "Powerstream 410mg":          ["#ff7f0e", "#ffaa44", "#ffd080"],   # oranges
    "Nichicon 575mg":             ["#2ca02c", "#5cd65c", "#99e699"],   # greens
    "Nichicon 140mg":             ["#17becf", "#63d8e8", "#aaeef7"],   # teals
    "Noname 600mg":               ["#9467bd", "#b39ddb", "#d1c4e9"],   # purples
    "15x10mm 10mAh 1400mg":       ["#d62728", "#ef5350", "#ff867c"],   # reds
    "Polybattery 1300mg":         ["#e377c2", "#f0a0d8", "#f9d0ec"],   # pinks
    "Yellow 712mg":               ["#bcbd22", "#dbdc65", "#eeeea0"],   # yellows
    "PowerStream 1300mg":         ["#8c564b", "#b5856b", "#d4a98a"],   # browns
    "PowerStream 15x10mm 1100mg": ["#7f7f7f", "#aaaaaa", "#cccccc"],   # greys
    "4009090 600mg 30mAh":        ["#f0027f", "#f771b1", "#fbb8d4"],   # hot pinks
    "400808 550mg 25mAh":         ["#386cb0", "#74a9d8", "#b2d4ee"],   # steel blues
    "501010 700mg 35mAh":         ["#bf5b17", "#e08040", "#f0b080"],   # burnt oranges
}
FALLBACK_PALETTES = [
    ["#f0027f", "#f771b1", "#fbb8d4"],   # hot pinks
    ["#386cb0", "#74a9d8", "#b2d4ee"],   # steel blues
    ["#bf5b17", "#e08040", "#f0b080"],   # burnt oranges
]

def battery_palette(battery_name: str, idx: int) -> list:
    """Return the 3-shade color list for a battery, by name or fallback index."""
    if battery_name in BATTERY_PALETTES:
        return BATTERY_PALETTES[battery_name]
    return FALLBACK_PALETTES[idx % len(FALLBACK_PALETTES)]

# ── OPT 1: Downsample — keep at most MAX_PLOT_ROWS rows per segment ───────────
MAX_PLOT_ROWS = 1000

def downsample_df(df, max_rows=MAX_PLOT_ROWS):
    """Uniform stride downsample — preserves curve shape exactly."""
    if len(df) > max_rows:
        step = max(1, len(df) // max_rows)
        return df.iloc[::step].reset_index(drop=True)
    return df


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
    current_col = find_col(df, ["<I>/mA", "I/mA", "control/mA", "control/V/mA", "Current/mA"])

    segments = build_current_segments(df, time_col, volt_col, current_col, min_current_ma)

    if len(segments) < 2:
        raise ValueError("Could not find both charge and discharge segments.")

    charge_candidates    = [s for s in segments if s["median_current_ma"] >  min_current_ma]
    discharge_candidates = [s for s in segments if s["median_current_ma"] < -min_current_ma]

    if not charge_candidates or not discharge_candidates:
        first_two = sorted(segments[:2], key=lambda s: s["abs_median_current_ma"])
        return first_two[0], first_two[1], time_col, volt_col, current_col

    best_discharge = max(
        discharge_candidates,
        key=lambda s: pd.to_numeric(s["data"][volt_col], errors="coerce").iloc[0]
    )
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

    t  = pd.to_numeric(seg_df[time_col],   errors="coerce").to_numpy()
    i  = pd.to_numeric(seg_df[current_col], errors="coerce").abs().to_numpy()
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


# ── OPT 2: Slim columns helper ────────────────────────────────────────────────

CAPACITY_COLS = [
    "Q discharge/mA.h", "Q charge/mA.h",
    "Q discharge/mAh",  "Q charge/mAh",
    "dq/mA.h", "(Q-Qo)/mA.h",
    "Capacity/mA.h", "Q charge/discharge/mA.h",
]

def slim_df(df, time_col, volt_col, current_col):
    """Keep only the columns actually used in charting + capacity."""
    keep = {time_col, volt_col, current_col}
    for c in CAPACITY_COLS:
        if c in df.columns:
            keep.add(c)
    return df[[c for c in df.columns if c in keep]].copy()


# ── Data loading ──────────────────────────────────────────────────────────────

def load_battery_group(group_name: str) -> list:
    csv_urls = BATTERY_GROUPS[group_name]
    records  = []

    for label, url in csv_urls.items():
        match = re.search(r'(\d+\.?\d*)\s*mA$', label, re.IGNORECASE)
        if not match:
            print(f"  SKIP {label} — could not parse discharge current")
            continue

        discharge_mA = float(match.group(1))
        battery      = label[:match.start()].strip()

        try:
            r = requests.get(url, timeout=20)
            r.raise_for_status()
            df = pd.read_csv(io.StringIO(r.text), engine="python")

            charge_seg, discharge_seg, time_col, volt_col, current_col = \
                first_charge_discharge_pair(df, min_current_ma=1.0)

            charge_df    = charge_seg["data"]
            discharge_df = discharge_seg["data"]

            # ── Scalar calculations on FULL data (accuracy preserved) ────────
            max_voltage = pd.to_numeric(charge_df[volt_col], errors="coerce").max()
            Q_dis = segment_capacity_mAh(discharge_df, time_col, current_col, kind="discharge")
            V_dis = pd.to_numeric(discharge_df[volt_col], errors="coerce").values
            E_mWh = abs(np.trapezoid(V_dis[:len(Q_dis)], Q_dis))
            t_ser = pd.to_numeric(discharge_df[time_col], errors="coerce")
            t_h   = (t_ser.iloc[-1] - t_ser.iloc[0]) / 3600
            P_mW  = E_mWh / t_h if t_h > 0 else discharge_mA * float(np.nanmean(V_dis))

            # ── OPT 1 + 2: slim then downsample for storage/plotting ─────────
            charge_df    = downsample_df(slim_df(charge_df,    time_col, volt_col, current_col))
            discharge_df = downsample_df(slim_df(discharge_df, time_col, volt_col, current_col))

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


# ── Chart builders ────────────────────────────────────────────────────────────

def _battery_order(records: list) -> list:
    """Return (battery_name, palette, [records]) groups in stable order."""
    seen = {}
    for r in records:
        seen.setdefault(r["battery"], []).append(r)
    groups = []
    for bi, (bname, recs) in enumerate(seen.items()):
        palette = battery_palette(bname, bi)
        groups.append((bname, palette, sorted(recs, key=lambda x: x["discharge_mA"])))
    return groups


def fig_capacity(records: list) -> go.Figure:
    """Voltage vs Capacity — discharge solid, charge dashed; each battery a color family."""
    fig = go.Figure()
    for bname, palette, recs in _battery_order(records):
        for ci, r in enumerate(recs):
            color       = palette[ci % len(palette)]
            I_dis       = r["discharge_mA"]
            time_col    = r["time_col"]
            volt_col    = r["volt_col"]
            current_col = r["current_col"]

            dis   = r["df_discharge"]
            Q_dis = segment_capacity_mAh(dis, time_col, current_col, kind="discharge")
            V_dis = smooth_series(pd.to_numeric(dis[volt_col], errors="coerce"), window=25)
            n = min(len(Q_dis), len(V_dis))
            fig.add_trace(go.Scatter(
                x=Q_dis[:n], y=V_dis[:n], mode="lines",
                name=f"{bname} · {I_dis:.0f} mA dis",
                legendgroup=bname,
                line=dict(color=color, width=2)
            ))

            chg   = r["df_charge"]
            Q_chg = segment_capacity_mAh(chg, time_col, current_col, kind="charge")
            V_chg = smooth_series(pd.to_numeric(chg[volt_col], errors="coerce"), window=25)
            n2 = min(len(Q_chg), len(V_chg))
            fig.add_trace(go.Scatter(
                x=Q_chg[:n2], y=V_chg[:n2], mode="lines",
                name=f"{bname} · {I_dis:.0f} mA chg",
                legendgroup=bname,
                line=dict(color=color, width=2, dash="dash")
            ))

    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                      xaxis_title="Capacity (mAh)", yaxis_title="Voltage (V)",
                      legend=dict(font=dict(size=9), groupclick="toggleitem"),
                      margin=dict(l=50, r=20, t=30, b=50))
    return fig


def fig_voltage_time(records: list) -> go.Figure:
    """Voltage vs Time — discharge only, time zeroed."""
    fig = go.Figure()
    for bname, palette, recs in _battery_order(records):
        for ci, r in enumerate(recs):
            color    = palette[ci % len(palette)]
            I_dis    = r["discharge_mA"]
            time_col = r["time_col"]
            volt_col = r["volt_col"]

            dis = r["df_discharge"].copy().reset_index(drop=True)
            t   = pd.to_numeric(dis[time_col], errors="coerce")
            t   = t - t.iloc[0]
            v   = smooth_series(dis[volt_col], window=25, passes=1)
            fig.add_trace(go.Scatter(
                x=t.values, y=v, mode="lines",
                name=f"{bname} · {I_dis:.0f} mA",
                legendgroup=bname,
                line=dict(color=color, width=2)
            ))

    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                      xaxis_title="Time (s)", yaxis_title="Voltage (V)",
                      legend=dict(font=dict(size=9), groupclick="toggleitem"),
                      margin=dict(l=50, r=20, t=30, b=50))
    return fig


def fig_energy_power(records: list) -> go.Figure:
    """Energy vs Power — scatter per battery with individual linear fits."""
    fig = go.Figure()
    for bname, palette, recs in _battery_order(records):
        powers_mW = np.array([r["power_mW"]   for r in recs])
        energies  = np.array([r["energy_mWh"] for r in recs])
        marker_color = palette[0]

        fig.add_trace(go.Scatter(
            x=powers_mW, y=energies, mode="markers+text",
            text=[f'({p:.0f} mW, {e:.1f} mWh)<br>{r["discharge_mA"]:.0f} mA'
                  for p, e, r in zip(powers_mW, energies, recs)],
            textposition="top right", textfont=dict(size=9),
            marker=dict(color=marker_color, size=10),
            name=f"{bname} data",
            legendgroup=bname,
        ))

        if len(powers_mW) >= 2:
            coeffs = np.polyfit(powers_mW, energies, 1)
            m, b   = coeffs
            P_fit  = np.linspace(0, max(powers_mW) * 1.3, 300)
            E_fit  = np.polyval(coeffs, P_fit)
            R2     = 1 - np.sum((energies - np.polyval(coeffs, powers_mW)) ** 2) / \
                         np.sum((energies - energies.mean()) ** 2)
            eq_str = f"{bname}: E={m:.3f}·P+{b:.1f} R²={R2:.2f}"
            fig.add_trace(go.Scatter(
                x=P_fit, y=E_fit, mode="lines",
                name=eq_str, legendgroup=bname,
                line=dict(color=marker_color, width=2, dash="dot")
            ))

    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                      xaxis=dict(title="Discharge Power (mW)", rangemode="tozero"),
                      yaxis=dict(title="Total Energy (mWh)",   rangemode="tozero"),
                      legend=dict(font=dict(size=9), groupclick="toggleitem"),
                      margin=dict(l=50, r=20, t=30, b=50))
    return fig


def tbl_summary(records: list) -> list:
    rows = []
    for _, _, recs in _battery_order(records):
        for r in recs:
            rows.append({
                "Battery":         r["battery"],
                "Discharge Rate":  f'{r["discharge_mA"]:.0f} mA',
                "Energy (mWh)":    f'{r["energy_mWh"]:.3f}',
                "Avg Power (mW)":  f'{r["power_mW"]:.2f}',
                "Max Voltage (V)": f'{r["max_voltage"]:.4f}',
            })
    return rows


# ── Custom battery: build synthetic record from summary values ────────────────

def synthetic_record(name, discharge_mA, capacity_mAh, energy_mWh,
                     avg_voltage_V, duration_s, max_charge_V):
    """
    Build a fake record dict from manually-entered summary stats.
    Generates idealised linear discharge/charge DataFrames for plotting.
    """
    n = 200  # number of synthetic points

    # Discharge: linear voltage drop from avg+offset to avg-offset over capacity
    v_start = avg_voltage_V * 1.05
    v_end   = avg_voltage_V * 0.85
    Q_dis   = np.linspace(0, capacity_mAh, n)
    V_dis   = np.linspace(v_start, v_end, n)
    t_dis   = np.linspace(0, duration_s, n)
    I_dis   = np.full(n, -discharge_mA)   # negative = discharge convention

    discharge_df = pd.DataFrame({
        "time/s":        t_dis,
        "Ewe/V":         V_dis,
        "control/V/mA":  I_dis,
        "Q discharge/mA.h": Q_dis,
    })

    # Charge: linear voltage rise from v_end back to max_charge_V
    Q_chg = np.linspace(0, capacity_mAh * 0.95, n)
    V_chg = np.linspace(avg_voltage_V * 0.9, max_charge_V, n)
    I_chg = np.full(n, discharge_mA * 0.5)  # positive = charge

    charge_df = pd.DataFrame({
        "time/s":        np.linspace(0, duration_s * 1.8, n),
        "Ewe/V":         V_chg,
        "control/V/mA":  I_chg,
        "Q charge/mA.h": Q_chg,
    })

    t_h  = duration_s / 3600.0
    P_mW = energy_mWh / t_h if t_h > 0 else discharge_mA * avg_voltage_V

    return {
        "battery":      name,
        "label":        f"{name} {discharge_mA:.0f}mA",
        "discharge_mA": float(discharge_mA),
        "df_charge":    charge_df,
        "df_discharge": discharge_df,
        "energy_mWh":   float(energy_mWh),
        "max_voltage":  float(max_charge_V),
        "power_mW":     float(P_mW),
        "time_col":     "time/s",
        "volt_col":     "Ewe/V",
        "current_col":  "control/V/mA",
        "custom":       True,
    }


# ── Layout ────────────────────────────────────────────────────────────────────

# Input field helper
def _num_input(id_, placeholder, step=None):
    return dbc.Input(
        id=id_, type="number", placeholder=placeholder,
        step=step or "any", size="sm", className="mb-2",
        style={"backgroundColor": "#2b3035", "color": "#f8f9fa",
               "border": "1px solid #495057", "borderRadius": "6px"}
    )

layout = html.Div([
    # Stores
    dcc.Store(id="batt-figs-store"),
    dcc.Store(id="batt-custom-store", data={}),      # {name: [record, ...]}
    dcc.Store(id="batt-selected-store", data=[list(BATTERY_GROUPS.keys())[0]]),  # mirrors dropdown value

    html.H4("🔋 Battery Characterization", className="mb-3"),

    # ── Top control row ────────────────────────────────────────────────────
    dbc.Row([
        # Saved battery multi-select dropdown
        dbc.Col([
            html.Label("Select Batteries:", className="fw-bold mb-1"),
            html.Div(id="batt-dropdown-container"),   # rebuilt when custom store changes
        ], width=4),

        # Load button
        dbc.Col([
            dbc.Button("Load / Refresh Data", id="batt-load-btn",
                       color="primary", className="mt-4"),
        ], width="auto", className="d-flex align-items-end pb-1"),

        # ── Add Custom Battery collapsible panel ───────────────────────────
        dbc.Col([
            dbc.Button(
                [html.Span("➕ Add Custom Battery"),
                 html.Span(" ▾", id="batt-add-caret", style={"fontSize": "0.8em"})],
                id="batt-add-toggle",
                color="secondary",
                className="mt-4",
                style={"borderRadius": "999px"},
            ),
            # The collapsible panel — appears directly below the button
            dbc.Collapse(
                html.Div([
                    # Arrow pointer
                    html.Div(style={
                        "width": 0, "height": 0,
                        "borderLeft": "8px solid transparent",
                        "borderRight": "8px solid transparent",
                        "borderBottom": "8px solid #495057",
                        "marginLeft": "20px",
                    }),
                    html.Div([
                        html.Div("Battery Name", className="small fw-bold mb-1 mt-2",
                                 style={"color": "#adb5bd"}),
                        dbc.Input(
                            id="cust-name", type="text",
                            placeholder="e.g. MyBattery 500mg",
                            size="sm", className="mb-2",
                            style={"backgroundColor": "#2b3035", "color": "#f8f9fa",
                                   "border": "1px solid #495057", "borderRadius": "6px"}
                        ),

                        dbc.Row([
                            dbc.Col([
                                html.Div("Discharge Rate (mA)", className="small fw-bold mb-1",
                                         style={"color": "#adb5bd"}),
                                _num_input("cust-rate", "e.g. 150"),
                            ], width=6),
                            dbc.Col([
                                html.Div("Total Capacity (mAh)", className="small fw-bold mb-1",
                                         style={"color": "#adb5bd"}),
                                _num_input("cust-capacity", "e.g. 10.5"),
                            ], width=6),
                        ], className="g-2"),

                        dbc.Row([
                            dbc.Col([
                                html.Div("Total Energy (mWh)", className="small fw-bold mb-1",
                                         style={"color": "#adb5bd"}),
                                _num_input("cust-energy", "e.g. 37.2"),
                            ], width=6),
                            dbc.Col([
                                html.Div("Avg Discharge Voltage (V)", className="small fw-bold mb-1",
                                         style={"color": "#adb5bd"}),
                                _num_input("cust-voltage", "e.g. 3.7", step=0.01),
                            ], width=6),
                        ], className="g-2"),

                        dbc.Row([
                            dbc.Col([
                                html.Div("Discharge Duration (s)", className="small fw-bold mb-1",
                                         style={"color": "#adb5bd"}),
                                _num_input("cust-duration", "e.g. 240"),
                            ], width=6),
                            dbc.Col([
                                html.Div("Max Charge Voltage (V)", className="small fw-bold mb-1",
                                         style={"color": "#adb5bd"}),
                                _num_input("cust-maxv", "e.g. 4.2", step=0.01),
                            ], width=6),
                        ], className="g-2"),

                        dbc.Button("Upload", id="batt-upload-btn",
                                   color="primary", size="sm",
                                   className="w-100 mt-1",
                                   style={"borderRadius": "999px"}),
                        html.Div(id="batt-upload-status",
                                 className="small mt-2 text-center",
                                 style={"color": "#adb5bd"}),
                    ], style={
                        "backgroundColor": "#2b3035",
                        "border":          "1px solid #495057",
                        "borderRadius":    "0.5rem",
                        "padding":         "12px 14px",
                        "minWidth":        "360px",
                    }),
                ], style={"position": "absolute", "zIndex": 1050, "marginTop": "2px"}),
                id="batt-add-collapse",
                is_open=False,
            ),
        ], width="auto", className="position-relative"),

        # Status text
        dbc.Col([
            html.Div(id="batt-status", className="mt-4 text-muted small"),
        ], width=True),
    ], className="mb-4 align-items-start"),

    # ── Pill glider tab bar ───────────────────────────────────────────────────
    html.Div([
        # Hidden store tracks active tab for callbacks
        dcc.Store(id="batt-active-tab", data="cap"),

        # Styles live in assets/pill_glider.css — auto-served by Dash
        html.Div([
            html.Div(id="pill-glider", className="pill-glider"),
            html.Button("Capacity Curves", id="pill-cap", className="pill-btn active",
                        **{"data-tab": "cap"}),
            html.Button("Voltage vs Time", id="pill-vt",  className="pill-btn",
                        **{"data-tab": "vt"}),
            html.Button("Energy vs Power", id="pill-ep",  className="pill-btn",
                        **{"data-tab": "ep"}),
            html.Button("Summary Table",   id="pill-tbl", className="pill-btn",
                        **{"data-tab": "tbl"}),
        ], id="pill-track", className="pill-track"),
    ]),

    # Clientside callback — moves glider + updates store (no round-trip)
    dcc.Store(id="_pill-dummy"),

    dcc.Loading(
        id="batt-loading",
        type="circle",
        color="#00bfff",
        children=html.Div(id="batt-tab-content"),
    ),
], className="p-3")


# ── Callbacks ─────────────────────────────────────────────────────────────────

# Clientside callback: sync .active class + move glider when active tab store changes
dash.clientside_callback(
    """
    function(activeTab) {
        const map    = {cap:"pill-cap", vt:"pill-vt", ep:"pill-ep", tbl:"pill-tbl"};
        const track  = document.getElementById("pill-track");
        const glider = document.getElementById("pill-glider");
        if (!track || !glider) return window.dash_clientside.no_update;

        const targetId = map[activeTab] || "pill-cap";
        const btns = track.querySelectorAll(".pill-btn");
        let targetBtn = null;

        btns.forEach(btn => {
            if (btn.id === targetId) { btn.classList.add("active");    targetBtn = btn; }
            else                     { btn.classList.remove("active"); }
        });

        if (targetBtn) {
            const trackRect = track.getBoundingClientRect();
            const btnRect   = targetBtn.getBoundingClientRect();
            const newLeft   = btnRect.left  - trackRect.left;
            const newWidth  = btnRect.width;

            const curLeft  = parseFloat(glider.style.left)  || 0;
            const curWidth = parseFloat(glider.style.width) || 0;

            if (curWidth === 0) {
                // Initial placement — no animation
                glider.style.transition = "none";
                glider.style.left  = newLeft  + "px";
                glider.style.width = newWidth + "px";
                // Re-enable transitions next frame
                requestAnimationFrame(() => {
                    glider.style.transition = "";
                });
            } else if (newLeft > curLeft) {
                // Moving RIGHT — right edge leads: stretch width first, then snap left
                glider.style.width = (newLeft - curLeft + newWidth) + "px";
                setTimeout(() => {
                    glider.style.left  = newLeft  + "px";
                    glider.style.width = newWidth + "px";
                }, 60);
            } else if (newLeft < curLeft) {
                // Moving LEFT — left edge leads: move left first, then shrink right
                glider.style.left  = newLeft + "px";
                glider.style.width = (curLeft - newLeft + curWidth) + "px";
                setTimeout(() => {
                    glider.style.width = newWidth + "px";
                }, 60);
            } else {
                glider.style.left  = newLeft  + "px";
                glider.style.width = newWidth + "px";
            }
        }
        return window.dash_clientside.no_update;
    }
    """,
    Output("_pill-dummy", "data"),
    Input("batt-active-tab", "data"),
    prevent_initial_call=False,
)



@callback(
    Output("batt-figs-store", "data"),
    Output("batt-status", "children"),
    Input("batt-load-btn", "n_clicks"),
    State("batt-selected-store", "data"),   # read from mirror store, not dynamic dropdown
    State("batt-custom-store", "data"),
    prevent_initial_call=True,
)
def load_data(n_clicks, group_names, custom_store):
    # group_names is a list (multi=True) or None
    if not group_names:
        return {}, "No battery selected."

    if isinstance(group_names, str):
        group_names = [group_names]

    custom_store  = custom_store or {}
    EMBEDDED_KEYS = set(BATTERY_GROUPS.keys())

    # Debug: show what keys are actually in custom_store
    custom_keys_debug = list(custom_store.keys())

    all_records = []
    statuses    = []

    for gname in group_names:
        if gname in EMBEDDED_KEYS:
            # Embedded battery — fetch from Google Sheets
            try:
                recs = load_battery_group(gname)
                if recs:
                    all_records.extend(recs)
                    statuses.append(f"✅ {gname}: {len(recs)} rates")
                else:
                    statuses.append(f"⚠️ {gname}: no data")
            except Exception as e:
                statuses.append(f"❌ {gname}: {e}")
        else:
            # Custom battery — look up by exact name first, then stripped
            matched_key = None
            for k in custom_store:
                if k == gname or k.strip() == gname.strip():
                    matched_key = k
                    break

            if matched_key:
                for entry in custom_store[matched_key]:
                    try:
                        rec = synthetic_record(
                            name         = matched_key,
                            discharge_mA = entry["discharge_mA"],
                            capacity_mAh = entry["capacity_mAh"],
                            energy_mWh   = entry["energy_mWh"],
                            avg_voltage_V= entry["avg_voltage_V"],
                            duration_s   = entry["duration_s"],
                            max_charge_V = entry["max_charge_V"],
                        )
                        all_records.append(rec)
                    except Exception as e:
                        statuses.append(f"❌ {matched_key} entry: {e}")
                statuses.append(f"✅ {matched_key} (custom): {len(custom_store[matched_key])} rates")
            else:
                statuses.append(f"⚠️ '{gname}' not found — custom keys: {custom_keys_debug}")

    if not all_records:
        return {}, " | ".join(statuses)

    try:
        store = {
            "fig_cap": pio.to_json(fig_capacity(all_records)),
            "fig_vt":  pio.to_json(fig_voltage_time(all_records)),
            "fig_ep":  pio.to_json(fig_energy_power(all_records)),
            "tbl":     tbl_summary(all_records),
        }
        return store, " | ".join(statuses)
    except Exception as e:
        return {}, f"❌ Chart build error: {e}"


@callback(
    Output("batt-active-tab", "data"),
    Input("pill-cap",  "n_clicks"),
    Input("pill-vt",   "n_clicks"),
    Input("pill-ep",   "n_clicks"),
    Input("pill-tbl",  "n_clicks"),
    prevent_initial_call=True,
)
def update_active_tab(c1, c2, c3, c4):
    from dash import ctx
    return ctx.triggered_id.replace("pill-", "") if ctx.triggered_id else "cap"


@callback(
    Output("batt-tab-content", "children"),
    Input("batt-active-tab", "data"),
    Input("batt-figs-store", "data"),
    prevent_initial_call=True,
)
def render_tab(active_tab, store):
    if not store:
        return dbc.Alert("Click 'Load / Refresh Data' to fetch battery data.", color="secondary")

    # OPT 4: Deserialise pre-built figure — no recomputation on tab switch
    if active_tab == "cap":
        return dcc.Graph(figure=pio.from_json(store["fig_cap"]), style={"height": "500px"})
    elif active_tab == "vt":
        return dcc.Graph(figure=pio.from_json(store["fig_vt"]),  style={"height": "500px"})
    elif active_tab == "ep":
        return dcc.Graph(figure=pio.from_json(store["fig_ep"]),  style={"height": "500px"})
    elif active_tab == "tbl":
        rows = store.get("tbl", [])
        if not rows:
            return dbc.Alert("No summary data.", color="warning")
        return dash_table.DataTable(
            data=rows,
            columns=[{"name": c, "id": c} for c in rows[0].keys()],
            style_header={"backgroundColor": "#2c3e50", "color": "white", "fontWeight": "bold"},
            style_data={"backgroundColor": "#1a252f", "color": "white"},
            style_cell={"textAlign": "center", "padding": "8px"},
            style_table={"overflowX": "auto"},
            # Stripe rows by battery group for readability
            style_data_conditional=[
                {"if": {"filter_query": '{Battery} = "Powerstream 300mg"'},
                 "backgroundColor": "#1a2a3f"},
                {"if": {"filter_query": '{Battery} = "Powerstream 410mg"'},
                 "backgroundColor": "#2a1f10"},
            ],
        )
    return html.Div("Unknown tab.")


# ── Toggle "Add Custom Battery" collapse ──────────────────────────────────────
@callback(
    Output("batt-add-collapse", "is_open"),
    Output("batt-add-caret",    "children"),
    Input("batt-add-toggle",    "n_clicks"),
    State("batt-add-collapse",  "is_open"),
    prevent_initial_call=True,
)
def toggle_add_panel(n, is_open):
    new_open = not is_open
    caret    = " ▴" if new_open else " ▾"
    return new_open, caret


# ── Single callback owns all writes to batt-custom-store ─────────────────────
# Triggered by Upload button OR a delete ✕ button — never both at once.
@callback(
    Output("batt-custom-store",  "data"),
    Output("batt-upload-status", "children"),
    Output("cust-name",          "value"),
    Output("cust-rate",          "value"),
    Output("cust-capacity",      "value"),
    Output("cust-energy",        "value"),
    Output("cust-voltage",       "value"),
    Output("cust-duration",      "value"),
    Output("cust-maxv",          "value"),
    # Triggers
    Input("batt-upload-btn",                        "n_clicks"),
    Input({"type": "batt-delete-btn", "index": ALL}, "n_clicks"),
    # Form values
    State("cust-name",     "value"),
    State("cust-rate",     "value"),
    State("cust-capacity", "value"),
    State("cust-energy",   "value"),
    State("cust-voltage",  "value"),
    State("cust-duration", "value"),
    State("cust-maxv",     "value"),
    State("batt-custom-store", "data"),
    prevent_initial_call=True,
)
def modify_custom_store(upload_clicks, delete_clicks,
                        name, rate, capacity, energy, voltage, duration, maxv,
                        store):
    nd    = dash.no_update
    store = dict(store or {})
    trig  = ctx.triggered_id

    # ── DELETE path ───────────────────────────────────────────────────────────
    if isinstance(trig, dict) and trig.get("type") == "batt-delete-btn":
        store.pop(trig.get("index", ""), None)
        return store, nd, nd, nd, nd, nd, nd, nd, nd

    # ── UPLOAD path ───────────────────────────────────────────────────────────
    if not name or not name.strip():
        return store, "⚠ Battery name required.", nd, nd, nd, nd, nd, nd, nd
    missing = [lbl for lbl, v in [
        ("Discharge Rate", rate), ("Capacity", capacity),
        ("Energy", energy),       ("Avg Voltage", voltage),
        ("Duration", duration),   ("Max Charge V", maxv),
    ] if v is None]
    if missing:
        return store, f"⚠ Missing: {', '.join(missing)}", nd, nd, nd, nd, nd, nd, nd

    name  = name.strip()
    entry = {
        "discharge_mA":  float(rate),
        "capacity_mAh":  float(capacity),
        "energy_mWh":    float(energy),
        "avg_voltage_V": float(voltage),
        "duration_s":    float(duration),
        "max_charge_V":  float(maxv),
    }
    store.setdefault(name, [])
    store[name] = [e for e in store[name] if e["discharge_mA"] != entry["discharge_mA"]]
    store[name].append(entry)
    store[name].sort(key=lambda e: e["discharge_mA"])

    return store, f"✅ Saved {name} @ {rate:.0f} mA", "", None, None, None, None, None, None


# ── Keep mirror store in sync with dropdown selection ─────────────────────────
@callback(
    Output("batt-selected-store", "data"),
    Input("batt-group-dropdown",  "value"),
    prevent_initial_call=True,
)
def sync_selected(value):
    if not value:
        return []
    return value if isinstance(value, list) else [value]


# ── Rebuild dropdown whenever custom store changes ────────────────────────────
@callback(
    Output("batt-dropdown-container", "children"),
    Input("batt-custom-store",        "data"),
    State("batt-selected-store",      "data"),
)
def rebuild_dropdown(custom_store, current_selection):
    custom_store      = custom_store or {}
    current_selection = current_selection or [list(BATTERY_GROUPS.keys())[0]]

    # Remove any selected items that no longer exist (e.g. after delete)
    all_valid = set(BATTERY_GROUPS.keys()) | set(custom_store.keys())
    current_selection = [v for v in current_selection if v in all_valid]
    if not current_selection:
        current_selection = [list(BATTERY_GROUPS.keys())[0]]

    # Dropdown options
    all_opts = (
        [{"label": k, "value": k} for k in BATTERY_GROUPS] +
        [{"label": k, "value": k} for k in sorted(custom_store.keys())]
    )

    # Custom battery delete-button list below the dropdown
    custom_items = []
    for cname in sorted(custom_store.keys()):
        rates = ", ".join(f'{e["discharge_mA"]:.0f}mA' for e in custom_store[cname])
        custom_items.append(
            html.Div([
                html.Div([
                    html.Span(cname, className="small fw-bold",
                              style={"color": "#f8f9fa"}),
                    html.Br(),
                    html.Span(f"Custom · {rates}", className="small",
                              style={"color": "#adb5bd", "fontSize": "0.75rem"}),
                ], style={"flex": 1}),
                html.Button(
                    "✕",
                    id={"type": "batt-delete-btn", "index": cname},
                    n_clicks=0,
                    style={
                        "background": "#dc3545", "color": "white",
                        "border": "none", "borderRadius": "4px",
                        "width": "22px", "height": "22px",
                        "lineHeight": "20px", "textAlign": "center",
                        "padding": "0", "cursor": "pointer",
                        "fontWeight": "bold", "fontSize": "0.7rem",
                        "flexShrink": 0,
                    }
                ),
            ], style={"display": "flex", "alignItems": "center",
                      "justifyContent": "space-between", "padding": "2px 0"})
        )

    return html.Div([
        dcc.Dropdown(
            id="batt-group-dropdown",
            options=all_opts,
            value=current_selection,   # restore previous selection
            multi=True,
            placeholder="Select one or more batteries...",
            style={"color": "#000"},
        ),
        html.Div(custom_items, className="mt-2") if custom_items else html.Div(),
    ])
