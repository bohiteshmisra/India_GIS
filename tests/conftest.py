import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["ADMIN_API_KEY"] = "test-key"
os.environ["DATAGOV_API_KEY"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    init_db()
    from scripts.seed_demo import seed
    db = SessionLocal()
    seed(db)
    db.close()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


def open_meteo_item(lat=26.8, lon=80.9):
    """Shape of one Open-Meteo forecast response (current + daily, past_days=30, forecast_days=7)."""
    from datetime import date, timedelta
    days = [(date.today() + timedelta(days=i)).isoformat() for i in range(-30, 7)]
    return {
        "latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata",
        "current": {"time": f"{date.today()}T13:15", "temperature_2m": 24.6, "relative_humidity_2m": 55,
                    "precipitation": 0.0, "wind_speed_10m": 7.9, "weather_code": 2},
        "daily": {"time": days, "temperature_2m_max": [28.0] * len(days), "temperature_2m_min": [12.5] * len(days),
                  "precipitation_sum": [1.0] * len(days), "precipitation_probability_max": [20] * len(days)},
    }
