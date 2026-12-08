"""Open-Meteo connector: current weather, 7-day forecast and past daily rainfall.

Free, no API key. Supports many coordinates in one call (comma-separated latitude /
longitude lists), so a whole district's villages are fetched in a few requests.
Docs: https://open-meteo.com/en/docs
"""
from app.config import get_settings
from app.connectors.base import get_json

CURRENT = "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code"
DAILY = "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max"
BATCH = 50


def fetch_points(points: list[tuple[float, float]], past_days: int = 30, forecast_days: int = 7) -> list[dict]:
    """points = [(lat, lon), ...] -> list of normalised dicts in the same order."""
    out: list[dict] = []
    url = get_settings().open_meteo_url
    for i in range(0, len(points), BATCH):
        chunk = points[i:i + BATCH]
        params = {
            "latitude": ",".join(f"{p[0]:.4f}" for p in chunk),
            "longitude": ",".join(f"{p[1]:.4f}" for p in chunk),
            "current": CURRENT, "daily": DAILY, "timezone": "Asia/Kolkata",
            "past_days": past_days, "forecast_days": forecast_days,
        }
        data = get_json(url, params)
        items = data if isinstance(data, list) else [data]
        out.extend(normalise(it) for it in items)
    return out


def normalise(item: dict) -> dict:
    cur = item.get("current", {}) or {}
    daily = item.get("daily", {}) or {}
    days = daily.get("time", []) or []
    rows = []
    for idx, d in enumerate(days):
        def g(k):
            arr = daily.get(k) or []
            return arr[idx] if idx < len(arr) else None
        rows.append({"date": d, "tmax": g("temperature_2m_max"), "tmin": g("temperature_2m_min"),
                     "precip": g("precipitation_sum"), "precip_prob": g("precipitation_probability_max")})
    return {
        "current": {"time": cur.get("time"), "temp_c": cur.get("temperature_2m"),
                    "humidity_pct": cur.get("relative_humidity_2m"), "precip_mm": cur.get("precipitation"),
                    "wind_kmh": cur.get("wind_speed_10m"), "weather_code": cur.get("weather_code")},
        "daily": rows,
    }


WEATHER_CODES = {0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog",
                 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle",
                 61: "Slight rain", 63: "Rain", 65: "Heavy rain", 71: "Slight snow", 73: "Snow",
                 75: "Heavy snow", 80: "Rain showers", 81: "Heavy showers", 82: "Violent showers",
                 95: "Thunderstorm", 96: "Thunderstorm, hail", 99: "Severe thunderstorm, hail"}
