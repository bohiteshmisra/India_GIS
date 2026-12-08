"""Post-install check: packages, time zone data, database and live API reachability.
Run:  windows\\verify.bat   (or python scripts/verify_install.py)"""
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OK, FAIL = "[ OK ]", "[FAIL]"
problems = 0


def check(label, fn):
    global problems
    try:
        detail = fn()
        print(f"{OK} {label}{': ' + str(detail) if detail else ''}")
    except Exception as e:  # report and continue
        problems += 1
        print(f"{FAIL} {label}: {str(e).splitlines()[0][:160]}")


def pkgs():
    import apscheduler, fastapi, httpx, shapely, sqlalchemy, uvicorn  # noqa: F401
    return f"fastapi {fastapi.__version__}, sqlalchemy {sqlalchemy.__version__}, shapely {shapely.__version__}"


def tz():
    from zoneinfo import ZoneInfo
    return str(ZoneInfo("Asia/Kolkata"))


def database():
    from sqlalchemy import func, select
    from app.db import SessionLocal, init_db
    from app.models import AdminUnit
    init_db()
    with SessionLocal() as db:
        return f"{db.scalar(select(func.count(AdminUnit.id)))} admin units"


def settings():
    from app.config import get_settings
    s = get_settings()
    if s.admin_api_key in ("", "change-me"):
        raise RuntimeError("ADMIN_API_KEY is still the default - change it in .env")
    return f"port {s.port}, datagov key {'set' if s.datagov_api_key else 'NOT set'}, proxy {s.http_proxy or 'none'}"


def open_meteo():
    from app.connectors import open_meteo as om
    r = om.fetch_points([(26.85, 80.95)], past_days=1, forecast_days=1)[0]
    return f"Lucknow now {r['current']['temp_c']} C"


def nasa():
    from app.connectors import nasa_power
    s, e = nasa_power.default_window(3)
    rows = nasa_power.fetch_daily(26.85, 80.95, s, e)
    return f"{len(rows)} days received"


def datagov():
    from app.config import get_settings
    from app.connectors.base import get_json
    s = get_settings()
    if not s.datagov_api_key:
        raise RuntimeError("DATAGOV_API_KEY not set")
    # LGD states dataset is not guaranteed to have an API; query the catalogue-wide endpoint
    # of any configured dataset, falling back to a key/format sanity call.
    from app.connectors.datagov import load_datasets
    ds = [d for d in load_datasets() if "PUT-RESOURCE-ID" not in d.get("resource_id", "")]
    if not ds:
        return "key set; no dataset mapped yet in data\\datagov_datasets.json (skipped)"
    data = get_json(f"{s.datagov_base_url}/{ds[0]['resource_id']}",
                    {"api-key": s.datagov_api_key, "format": "json", "limit": 1}, retries=1)
    return f"{ds[0]['key']}: total {data.get('total')} records"


check("Python packages", pkgs)
check("Time zone data", tz)
check("Settings (.env)", settings)
check("Database", database)
check("Open-Meteo (live weather)", open_meteo)
check("NASA POWER (rainfall)", nasa)
check("data.gov.in", datagov)
print("\nAll checks passed." if not problems else f"\n{problems} check(s) failed. Network failures usually mean "
      "the server needs HTTP_PROXY in .env or a firewall rule for outbound HTTPS.")
sys.exit(1 if problems else 0)
