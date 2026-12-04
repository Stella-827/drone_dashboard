"""Run this from your drone_dashboard folder to test URL access.
   python test_urls.py
"""
import requests

URLS = {
    "100mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vT-ePNOrienMhNPNm-EMpMeQcIlcHRQ5JliV74yGICxAw_yUmN227IheSb1N7X4fMOVN6Hi0_CqVktP/pub?gid=801839912&single=true&output=csv",
    "150mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vRPGghzzrQr23vE295LtwRCLz1ozj3yrdxVM3bKTjgSwbW-MYmsd82W3JTs9XWigMKrSz9DF7IFsE8h/pub?gid=838611397&single=true&output=csv",
    "200mA": "https://docs.google.com/spreadsheets/d/e/2PACX-1vSMYZUD4EVdGIcXvzNzcI-6OKJ8RB40laGtZmxvKvFwQXMJQ_N2Vk3wX8aK728xtVOyPLU1y0NPc4RK/pub?gid=312038024&single=true&output=csv",
}

for label, url in URLS.items():
    try:
        r = requests.get(url, timeout=15)
        print(f"{label}: HTTP {r.status_code}  |  {len(r.text)} chars")
        if r.status_code == 200:
            lines = r.text.strip().splitlines()
            print(f"       First line (header): {lines[0][:120]}")
            print(f"       Second line (data):  {lines[1][:120] if len(lines) > 1 else '(empty)'}")
        else:
            print(f"       Response: {r.text[:200]}")
    except Exception as e:
        print(f"{label}: ERROR — {e}")
    print()
