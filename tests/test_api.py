from app.connectors import nasa_power, open_meteo
from tests.conftest import open_meteo_item

KEY = {"X-API-Key": "test-key"}


def first_state(client):
    return client.get("/api/v1/units", params={"level": "state", "q": "Uttar"}).json()[0]


def test_health_and_meta(client):
    h = client.get("/api/v1/health").json()
    assert h["status"] == "ok" and h["units"] == 770
    m = client.get("/api/v1/meta").json()
    assert [lv["key"] for lv in m["levels"]] == ["state", "district", "block", "gp", "village"]
    assert set(m["parameters"]) == {"population", "crop", "rainfall", "weather"}
    assert "Rice|Kharif" in m["dimensions"]["crop"]


def test_hierarchy_navigation(client):
    st = first_state(client)
    d = client.get(f"/api/v1/units/{st['id']}").json()
    assert d["child_level"] == "district" and d["children_count"] == 4
    dist = client.get(f"/api/v1/units/{st['id']}/children").json()[0]
    village = client.get("/api/v1/units", params={"level": "village", "q": "Demo Village 1.1.1.1"}).json()[0]
    crumbs = client.get(f"/api/v1/units/{village['id']}").json()["breadcrumb"]
    assert [c["level"] for c in crumbs] == ["state", "district", "block", "gp", "village"]
    assert dist["state"] == st["name"]
    by_code = client.get(f"/api/v1/units/by-code/state/{st['code']}").json()
    assert by_code["id"] == st["id"]


def test_geojson_choropleth_and_rollup(client):
    st = first_state(client)
    fc = client.get("/api/v1/geojson", params={"level": "district", "parent_id": st["id"],
                                                "parameter": "population", "metric": "total"}).json()
    assert fc["type"] == "FeatureCollection" and len(fc["features"]) == 4
    assert all(f["properties"]["value"] for f in fc["features"])
    # state total is the roll-up of all its villages
    state_val = client.get("/api/v1/compare", params={"level": "state", "parameter": "population",
                                                      "metric": "total"}).json()
    up = next(r for r in state_val if r["id"] == st["id"])
    assert up["source"] == "ROLLUP"
    assert abs(up["value"] - sum(f["properties"]["value"] for f in fc["features"])) < 1


def test_crop_dimension_and_periods(client):
    periods = client.get("/api/v1/periods", params={"parameter": "crop", "metric": "production_tonnes",
                                                    "level": "district", "dimension": "Wheat|Rabi"}).json()
    assert periods[0] == "2023-24"
    rows = client.get("/api/v1/compare", params={"level": "district", "parameter": "crop",
                                                 "metric": "production_tonnes", "dimension": "Wheat|Rabi",
                                                 "period": "2022-23"}).json()
    assert len(rows) == 40 and rows[0]["rank"] == 1 and rows[0]["value"] >= rows[-1]["value"]


def test_export_csv(client):
    r = client.get("/api/v1/export.csv", params={"level": "state", "parameter": "population", "metric": "total"})
    assert r.status_code == 200 and r.text.splitlines()[0].startswith("rank,unit_id")
    assert len(r.text.splitlines()) == 11


def test_locate(client):
    hits = client.get("/api/v1/locate", params={"lat": 26.1, "lon": 79.1}).json()
    assert [h["level"] for h in hits] == ["state", "district", "block", "gp", "village"]


def test_live_weather_uses_open_meteo(client, monkeypatch):
    calls = []

    def fake_get_json(url, params=None, **kw):
        calls.append(params)
        n = len(params["latitude"].split(","))
        return open_meteo_item() if n == 1 else [open_meteo_item() for _ in range(n)]

    monkeypatch.setattr(open_meteo, "get_json", fake_get_json)
    st = first_state(client)
    w = client.get(f"/api/v1/live/weather/{st['id']}", params={"refresh": True}).json()
    assert w["current"]["temp_c"] == 24.6 and w["current"]["condition"] == "Partly cloudy"
    assert len(w["forecast"]) == 7 and w["forecast"][0]["tmax"] == 28.0
    # map layer for weather batches all districts in one call
    calls.clear()
    fc = client.get("/api/v1/geojson", params={"level": "district", "parent_id": st["id"],
                                                "parameter": "weather", "metric": "temp_c"}).json()
    assert len(calls) == 1 and fc["meta"]["count_with_value"] == 4
    rain = client.get(f"/api/v1/live/rainfall/{st['id']}").json()
    assert rain["days"] == 30 and rain["total_mm"] == 30.0


def test_live_rainfall_nasa(client, monkeypatch):
    def fake(url, params=None, **kw):
        s, e = params["start"], params["end"]
        return {"properties": {"parameter": {"PRECTOTCORR": {s: 3.2, e: -999.0}, "T2M": {s: 20.1, e: 21.0},
                                             "RH2M": {s: 60.0, e: 62.0}}}}
    monkeypatch.setattr(nasa_power, "get_json", fake)
    st = first_state(client)
    r = client.get(f"/api/v1/live/rainfall/{st['id']}", params={"source": "NASA_POWER", "refresh": True}).json()
    assert r["source"] == "NASA_POWER" and r["series"][0]["value"] == 3.2 and r["series"][-1]["value"] is None


def test_ingest_requires_key_and_upserts(client):
    obs = [{"level": "village", "code": "DEMO-S01-D1-B1-G1-V1", "parameter": "rainfall", "metric": "daily_mm",
            "period": "2026-12-01", "value": 12.5, "source": "PUSH"}]
    assert client.post("/api/v1/ingest/observations", json=obs).status_code == 401
    r = client.post("/api/v1/ingest/observations", json=obs, headers=KEY).json()
    assert r["upserted"] == 1 and not r["errors"]
    r = client.post("/api/v1/ingest/units", headers=KEY, json=[
        {"level": "village", "code": "NEW-1", "name": "Pushed Village", "parent_level": "gp",
         "parent_code": "DEMO-S01-D1-B1-G1", "lat": 25.0, "lon": 84.0}]).json()
    assert r["upserted"] == 1
    assert client.get("/api/v1/units/by-code/village/NEW-1").json()["state"]


def test_refresh_job_validation(client):
    assert client.post("/api/v1/refresh/unknown", headers=KEY).status_code == 400
    r = client.post("/api/v1/refresh/rollup", headers=KEY).json()
    assert r["status"] == "ok"
    runs = client.get("/api/v1/ingest/runs").json()
    assert runs[0]["job"] == "rollup"


def test_ui_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "India GIS Data Portal" in r.text
    assert client.get("/static/app.js").status_code == 200


def test_concurrent_live_requests_do_not_collide(client, monkeypatch):
    """Weather and rainfall panels load in parallel; both trigger an on-demand fetch."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    def slow(url, params=None, **kw):
        time.sleep(0.2)
        n = len(params["latitude"].split(","))
        return open_meteo_item() if n == 1 else [open_meteo_item() for _ in range(n)]

    monkeypatch.setattr(open_meteo, "get_json", slow)
    gp = client.get("/api/v1/units", params={"level": "gp", "q": "Demo GP 2.2.2"}).json()[0]
    urls = [f"/api/v1/live/weather/{gp['id']}", f"/api/v1/live/rainfall/{gp['id']}"] * 3
    with ThreadPoolExecutor(6) as ex:
        codes = [r.status_code for r in ex.map(client.get, urls)]
    assert codes == [200] * 6
