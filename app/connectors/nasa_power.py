"""NASA POWER connector (daily, agroclimatology community). Public, no key.
Docs: https://power.larc.nasa.gov/docs/services/api/temporal/daily/

PRECTOTCORR = bias-corrected precipitation (mm/day), T2M = 2 m temperature (°C),
RH2M = relative humidity (%). Values of -999 mean 'missing'.
"""
from datetime import date, timedelta

from app.config import get_settings
from app.connectors.base import get_json

PARAMS = "PRECTOTCORR,T2M,RH2M"


def fetch_daily(lat: float, lon: float, start: date, end: date) -> list[dict]:
    params = {"parameters": PARAMS, "community": "AG", "latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}",
              "start": start.strftime("%Y%m%d"), "end": end.strftime("%Y%m%d"), "format": "JSON"}
    data = get_json(get_settings().nasa_power_url, params)
    return parse(data)


def parse(data: dict) -> list[dict]:
    p = (data.get("properties") or {}).get("parameter") or {}
    rain = p.get("PRECTOTCORR", {}) or {}
    t2m = p.get("T2M", {}) or {}
    rh = p.get("RH2M", {}) or {}

    def clean(v):
        return None if v is None or v <= -998 else v

    rows = []
    for k in sorted(rain):
        rows.append({"date": f"{k[:4]}-{k[4:6]}-{k[6:8]}", "rain_mm": clean(rain.get(k)),
                     "t2m_c": clean(t2m.get(k)), "rh_pct": clean(rh.get(k))})
    return rows


def default_window(days: int = 30) -> tuple[date, date]:
    # NASA POWER near-real-time lags by a few days
    end = date.today() - timedelta(days=3)
    return end - timedelta(days=days - 1), end
