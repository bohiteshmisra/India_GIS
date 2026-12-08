"""Import the admin hierarchy from Local Government Directory (LGD) CSV downloads.

Download from https://lgdirectory.gov.in -> Download Directory, e.g.
  "Subdistrict, Village, Development Block and GPs Mapping" (one state at a time),
save as CSV, then run:

  python scripts\\import_lgd.py path\\to\\lgd_mapping.csv

Column names differ slightly between LGD reports, so headers are matched by keywords
("state code", "district name", "block code", "local body code", "village code", ...).
Use --show-columns to see how your file was interpreted. A file in the portal's own
standard format (level,code,name,parent_level,parent_code[,census_code,lat,lon]) is
detected automatically.
"""
import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal, init_db  # noqa: E402
from app.models import AdminUnit  # noqa: E402
from app.services.repository import upsert_unit  # noqa: E402

# level -> (code keywords, name keywords)
PATTERNS = {
    "state": (["state code", "state lgd code"], ["state name"]),
    "district": (["district code", "district lgd code"], ["district name"]),
    "block": (["block code", "development block code", "block lgd code"], ["block name", "development block name"]),
    "gp": (["local body code", "gram panchayat code", "gp code", "village panchayat code"],
           ["local body name", "gram panchayat name", "gp name", "village panchayat name"]),
    "village": (["village code", "village lgd code"], ["village name"]),
}


def _norm(h: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", h.lower())).strip()


def detect(headers: list[str]) -> dict[str, dict]:
    nh = {_norm(h): h for h in headers}
    found = {}
    for level, (code_kw, name_kw) in PATTERNS.items():
        code = next((nh[n] for n in nh for k in code_kw if n.startswith(k) and "census" not in n), None)
        # prefer English name column
        names = [nh[n] for n in nh for k in name_kw if n.startswith(k)]
        name = next((c for c in names if "english" in c.lower()), names[0] if names else None)
        if code and name:
            found[level] = {"code": code, "name": name}
    census = next((nh[n] for n in nh if "census" in n and "village" in n), None) or \
        next((nh[n] for n in nh if "census" in n), None)
    if census:
        found.setdefault("village", {})["census"] = census
    return found


def import_standard(rows, db) -> int:
    n = 0
    for r in rows:
        parent = None
        if r.get("parent_level") and r.get("parent_code"):
            parent = db.scalar(select(AdminUnit).where(AdminUnit.level == r["parent_level"],
                                                       AdminUnit.code == r["parent_code"]))
        lat = float(r["lat"]) if r.get("lat") else None
        lon = float(r["lon"]) if r.get("lon") else None
        upsert_unit(db, level=r["level"], code=r["code"], name=r["name"], parent=parent,
                    census_code=r.get("census_code") or None, lat=lat, lon=lon, source="LGD")
        n += 1
        if n % 2000 == 0:
            db.commit()
            print(f"  {n} units...")
    return n


def import_lgd(rows, cols, db) -> int:
    n, cache = 0, {}
    order = [lv for lv in ("state", "district", "block", "gp", "village") if lv in cols and "code" in cols[lv]]
    for r in rows:
        parent = None
        for lv in order:
            code = (r.get(cols[lv]["code"]) or "").strip()
            name = (r.get(cols[lv]["name"]) or "").strip()
            if not code or not name:
                break
            key = (lv, code)
            if key not in cache:
                census = r.get(cols[lv].get("census", "")) if lv == "village" else None
                cache[key] = upsert_unit(db, level=lv, code=code, name=name.title() if name.isupper() else name,
                                         parent=parent, census_code=(census or None), source="LGD")
                n += 1
            parent = cache[key]
        if n and n % 2000 == 0:
            db.commit()
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", help="LGD CSV download or portal standard CSV")
    ap.add_argument("--encoding", default="utf-8-sig")
    ap.add_argument("--show-columns", action="store_true")
    a = ap.parse_args()
    init_db()
    with open(a.csv, newline="", encoding=a.encoding, errors="replace") as fh:
        reader = csv.DictReader(fh)
        headers = reader.fieldnames or []
        db = SessionLocal()
        try:
            if {"level", "code", "name"} <= set(headers):
                print("standard portal format detected")
                n = import_standard(reader, db)
            else:
                cols = detect(headers)
                print("detected columns:", cols)
                if a.show_columns:
                    return
                if not cols:
                    sys.exit("could not recognise LGD columns - use --show-columns and check the header row")
                n = import_lgd(reader, cols, db)
            db.commit()
            print(f"done: {n} units created/updated")
        finally:
            db.close()


if __name__ == "__main__":
    main()
