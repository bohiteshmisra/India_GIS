"""Attach boundary polygons (GeoJSON or ESRI Shapefile) to admin units.

Sources: Survey of India / state GIS cells / Bhuvan Panchayat (official) or open
datasets such as DataMeet (community). Coordinates must be WGS84 (EPSG:4326) -
reproject in QGIS first if needed.

Examples
  python scripts\\import_boundaries.py districts.geojson --level district --code-field dtcode11 --name-field dtname
  python scripts\\import_boundaries.py villages.shp --level village --code-field LGD_CODE --name-field VILL_NAME \\
          --parent-level gp --parent-code-field GP_LGD --create

Matching: by --code-field against the unit's LGD code (or census code with
--match census); with --match name, by normalised name (+ --state-field to disambiguate).
--create makes units that are not yet in the database.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal, init_db  # noqa: E402
from app.models import AdminUnit  # noqa: E402
from app.services.geo import geometry_stats  # noqa: E402
from app.services.repository import find_unit_by_name, upsert_unit  # noqa: E402


def read_features(path: Path):
    if path.suffix.lower() in (".geojson", ".json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        for f in data.get("features", []):
            yield f.get("properties") or {}, f.get("geometry")
    elif path.suffix.lower() == ".shp":
        import shapefile  # pyshp
        with shapefile.Reader(str(path), encoding="utf-8", encodingErrors="replace") as r:
            names = [f[0] for f in r.fields[1:]]
            for sr in r.iterShapeRecords():
                yield dict(zip(names, sr.record)), sr.shape.__geo_interface__
    else:
        sys.exit("supported: .geojson / .json / .shp")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--level", required=True, choices=["state", "district", "block", "gp", "village"])
    ap.add_argument("--code-field")
    ap.add_argument("--name-field")
    ap.add_argument("--state-field")
    ap.add_argument("--match", choices=["code", "census", "name"], default="code")
    ap.add_argument("--parent-level")
    ap.add_argument("--parent-code-field")
    ap.add_argument("--create", action="store_true")
    a = ap.parse_args()
    init_db()
    db = SessionLocal()
    matched = created = skipped = 0
    try:
        for props, geom in read_features(Path(a.file)):
            if not geom:
                skipped += 1
                continue
            code = str(props.get(a.code_field, "")).strip() if a.code_field else ""
            if code.endswith(".0"):
                code = code[:-2]
            name = str(props.get(a.name_field, "")).strip() if a.name_field else ""
            unit = None
            if a.match == "code" and code:
                unit = db.scalar(select(AdminUnit).where(AdminUnit.level == a.level, AdminUnit.code == code))
            elif a.match == "census" and code:
                unit = db.scalar(select(AdminUnit).where(AdminUnit.level == a.level, AdminUnit.census_code == code))
            elif a.match == "name" and name:
                unit = find_unit_by_name(db, a.level, name, props.get(a.state_field) if a.state_field else None)
            if unit:
                unit.geometry = geom
                for k, v in geometry_stats(geom).items():
                    setattr(unit, k, v)
                matched += 1
            elif a.create and code and name:
                parent = None
                if a.parent_level and a.parent_code_field:
                    pc = str(props.get(a.parent_code_field, "")).strip().removesuffix(".0")
                    parent = db.scalar(select(AdminUnit).where(AdminUnit.level == a.parent_level,
                                                               AdminUnit.code == pc))
                upsert_unit(db, level=a.level, code=code, name=name, parent=parent, geometry=geom, source="IMPORT")
                created += 1
            else:
                skipped += 1
            if (matched + created) % 1000 == 0:
                db.commit()
        db.commit()
    finally:
        db.close()
    print(f"matched={matched} created={created} skipped={skipped}")


if __name__ == "__main__":
    main()
