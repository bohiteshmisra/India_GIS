import csv

from app.connectors import datagov
from app.connectors.open_meteo import normalise
from app.services.repository import norm_name
from tests.conftest import open_meteo_item


def test_name_normalisation():
    assert norm_name("Bara Banki") == norm_name("Barabanki")
    assert norm_name("Jammu & Kashmir") == norm_name("Jammu and Kashmir")
    assert norm_name("Purnia (Purnea)") == "purnia"


def test_open_meteo_normalise():
    n = normalise(open_meteo_item())
    assert n["current"]["temp_c"] == 24.6 and len(n["daily"]) == 37


def test_datagov_mapping():
    ds = {"parameter": "crop", "level": "district",
          "fields": {"state": "state_name", "district": "district_name", "period": "crop_year",
                     "crop": "crop", "season": "season"},
          "metrics": {"area_ha": {"field": "area_", "unit": "ha"},
                      "production_tonnes": {"field": "production_", "unit": "tonnes", "scale": 1000}}}
    rec = {"state_name": "Bihar", "district_name": "PATNA", "crop_year": "2019", "season": "Kharif     ",
           "crop": "Rice", "area_": "1,234", "production_": "NA"}
    rows = datagov.map_record(rec, ds)
    assert len(rows) == 1 and rows[0]["value"] == 1234 and rows[0]["dimension"] == "Rice|Kharif"


def test_datagov_pagination(monkeypatch):
    pages = [{"total": 3, "records": [{"a": 1}, {"a": 2}]}, {"total": 3, "records": [{"a": 3}]}]
    seen = []

    def fake(url, params=None, client=None, **kw):
        seen.append(params["offset"])
        return pages[len(seen) - 1]

    monkeypatch.setattr(datagov, "get_json", fake)
    recs = datagov.fetch_records("abc", {"state_name": "Bihar"})
    assert len(recs) == 3 and seen == [0, 2]


def test_import_lgd_standard_and_lgd_format(tmp_path, db):
    from scripts.import_lgd import detect, import_lgd
    hdr = ["S No.", "State Code", "State Name (In English)", "District Code", "District Name (In English)",
           "Block Code", "Block Name (In English)", "Local Body Code", "Local Body Name (In English)",
           "Village Code", "Village Name (In English)", "Census 2011 Code"]
    cols = detect(hdr)
    assert set(cols) >= {"state", "district", "block", "gp", "village"}
    p = tmp_path / "lgd.csv"
    with open(p, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(hdr)
        w.writerow([1, "999", "TEST STATE", "9991", "TEST DISTRICT", "99911", "Test Block", "999111", "Test GP",
                    "9991111", "Test Village", "123456"])
    with open(p, newline="") as fh:
        n = import_lgd(csv.DictReader(fh), cols, db)
    db.commit()
    assert n == 5
    from sqlalchemy import select
    from app.models import AdminUnit
    v = db.scalar(select(AdminUnit).where(AdminUnit.level == "village", AdminUnit.code == "9991111"))
    assert v.census_code == "123456" and v.district_name == "Test District" and v.state_name == "Test State"
