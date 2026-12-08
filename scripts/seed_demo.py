"""Load a SYNTHETIC demonstration dataset so the portal can be tried before real LGD,
boundary and census files are imported.

* 10 real state names placed at their approximate centres, drawn as rectangles
* each subdivided into demo districts > blocks > gram panchayats > villages (grid cells)
* random but repeatable population, crop and rainfall values (source = DEMO)

Live weather / rainfall calls use the real centroid coordinates, so those values are real.
Remove everything with:  python scripts\\seed_demo.py --clear
"""
import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import delete, select  # noqa: E402

from app.db import SessionLocal, init_db  # noqa: E402
from app.models import AdminUnit, Observation  # noqa: E402
from app.services.live import rollup  # noqa: E402
from app.services.repository import upsert_obs, upsert_unit  # noqa: E402

# name, centre lat, centre lon, half-height, half-width (degrees, approximate)
STATES = [
    ("Uttar Pradesh", 26.9, 80.9, 1.6, 2.6), ("Maharashtra", 19.4, 76.0, 1.8, 2.6),
    ("Madhya Pradesh", 23.6, 78.3, 1.6, 2.8), ("Rajasthan", 26.6, 73.8, 2.0, 2.4),
    ("Bihar", 25.8, 85.6, 0.9, 1.6), ("Karnataka", 14.8, 76.0, 1.8, 1.3),
    ("Tamil Nadu", 11.0, 78.4, 1.4, 1.1), ("Punjab", 30.9, 75.4, 0.8, 0.9),
    ("West Bengal", 23.2, 87.9, 1.2, 0.8), ("Gujarat", 22.6, 71.6, 1.2, 1.7),
]
CROPS = [("Rice", "Kharif"), ("Wheat", "Rabi"), ("Maize", "Kharif"), ("Pulses", "Rabi"), ("Sugarcane", "Whole Year")]
YIELD = {"Rice": 2.8, "Wheat": 3.4, "Maize": 3.0, "Pulses": 0.9, "Sugarcane": 80.0}


def rect(lat0, lon0, lat1, lon1):
    return {"type": "Polygon", "coordinates": [[[lon0, lat0], [lon1, lat0], [lon1, lat1], [lon0, lat1], [lon0, lat0]]]}


def split(lat0, lon0, lat1, lon1, rows, cols):
    dh, dw = (lat1 - lat0) / rows, (lon1 - lon0) / cols
    for r in range(rows):
        for c in range(cols):
            yield lat0 + r * dh, lon0 + c * dw, lat0 + (r + 1) * dh, lon0 + (c + 1) * dw


def clear(db):
    ids = list(db.scalars(select(AdminUnit.id).where(AdminUnit.source == "DEMO")))
    db.execute(delete(Observation).where(Observation.unit_id.in_(ids)))
    for lv in ["village", "gp", "block", "district", "state"]:
        db.execute(delete(AdminUnit).where(AdminUnit.source == "DEMO", AdminUnit.level == lv))
    db.commit()
    print(f"removed {len(ids)} demo units")


def seed(db):
    rnd = random.Random(2026)
    n_units = 0
    for si, (sname, clat, clon, hh, hw) in enumerate(STATES, 1):
        s_box = (clat - hh, clon - hw, clat + hh, clon + hw)
        st = upsert_unit(db, level="state", code=f"DEMO-S{si:02d}", name=sname, geometry=rect(*s_box), source="DEMO")
        n_units += 1
        for di, d_box in enumerate(split(*s_box, 2, 2), 1):
            dist = upsert_unit(db, level="district", code=f"{st.code}-D{di}", name=f"{sname} Demo District {di}",
                               parent=st, geometry=rect(*d_box), source="DEMO")
            n_units += 1
            # district-level crop and rainfall statistics
            for year in ("2021-22", "2022-23", "2023-24"):
                for crop, season in CROPS:
                    area = rnd.uniform(5_000, 120_000)
                    y = YIELD[crop] * rnd.uniform(0.75, 1.25)
                    dim = f"{crop}|{season}"
                    upsert_obs(db, unit_id=dist.id, parameter="crop", metric="area_ha", period=year,
                               value=round(area), unit="ha", dimension=dim, source="DEMO")
                    upsert_obs(db, unit_id=dist.id, parameter="crop", metric="production_tonnes", period=year,
                               value=round(area * y), unit="tonnes", dimension=dim, source="DEMO")
                    upsert_obs(db, unit_id=dist.id, parameter="crop", metric="yield_t_ha", period=year,
                               value=round(y, 2), unit="t/ha", dimension=dim, source="DEMO")
            normal = rnd.uniform(500, 1600)
            for yr in ("2021", "2022", "2023", "2024"):
                actual = normal * rnd.uniform(0.7, 1.3)
                upsert_obs(db, unit_id=dist.id, parameter="rainfall", metric="annual_mm", period=yr,
                           value=round(actual), unit="mm", source="DEMO")
                upsert_obs(db, unit_id=dist.id, parameter="rainfall", metric="normal_mm", period=yr,
                           value=round(normal), unit="mm", source="DEMO")
                upsert_obs(db, unit_id=dist.id, parameter="rainfall", metric="departure_pct", period=yr,
                           value=round((actual - normal) / normal * 100, 1), unit="%", source="DEMO")
            for bi, b_box in enumerate(split(*d_box, 1, 2), 1):
                blk = upsert_unit(db, level="block", code=f"{dist.code}-B{bi}", name=f"Demo Block {di}.{bi}",
                                  parent=dist, geometry=rect(*b_box), source="DEMO")
                n_units += 1
                for gi, g_box in enumerate(split(*b_box, 2, 1), 1):
                    gp = upsert_unit(db, level="gp", code=f"{blk.code}-G{gi}", name=f"Demo GP {di}.{bi}.{gi}",
                                     parent=blk, geometry=rect(*g_box), source="DEMO")
                    n_units += 1
                    for vi, v_box in enumerate(split(*g_box, 1, 3), 1):
                        v = upsert_unit(db, level="village", code=f"{gp.code}-V{vi}",
                                        name=f"Demo Village {di}.{bi}.{gi}.{vi}", parent=gp,
                                        geometry=rect(*v_box), source="DEMO")
                        n_units += 1
                        total = rnd.randint(800, 12000)
                        female = int(total * rnd.uniform(0.47, 0.50))
                        lit = int(total * rnd.uniform(0.55, 0.85))
                        for m, val in {"total": total, "female": female, "male": total - female,
                                       "households": total // rnd.randint(4, 6), "literates": lit,
                                       "sc": int(total * rnd.uniform(0.1, 0.3)),
                                       "st": int(total * rnd.uniform(0.0, 0.15)),
                                       "literacy_rate": round(lit / total * 100, 1),
                                       "sex_ratio": round(female / (total - female) * 1000)}.items():
                            upsert_obs(db, unit_id=v.id, parameter="population", metric=m, period="2011",
                                       value=val, source="DEMO")
        db.commit()
        print(f"  {sname}: done")
    print(f"seeded {n_units} demo units")
    print(rollup(db))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clear", action="store_true", help="remove demo data instead of loading it")
    a = ap.parse_args()
    init_db()
    db = SessionLocal()
    try:
        clear(db) if a.clear else seed(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
