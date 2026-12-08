"""Bulk-load parameter values from CSV (Census PCA, crop statistics, IMD rainfall, etc.).

Required columns:  level, code, parameter, metric, period, value
Optional columns:  unit, dimension, source

  python scripts\\import_observations.py census_village_pca.csv --source CENSUS_2011
  python scripts\\import_observations.py crop_stats.csv --source IMPORT --rollup

Wide files (one column per metric) can be loaded with --wide:
  python scripts\\import_observations.py pca.csv --wide --level village --code-col village_code \\
      --parameter population --period 2011 --map total=TOT_P male=TOT_M female=TOT_F households=No_HH
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.connectors.datagov import to_number  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.models import AdminUnit  # noqa: E402
from app.services.catalog import metric_meta  # noqa: E402
from app.services.live import rollup  # noqa: E402
from app.services.repository import upsert_obs  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--source", default="IMPORT")
    ap.add_argument("--rollup", action="store_true", help="aggregate to parent levels afterwards")
    ap.add_argument("--wide", action="store_true")
    ap.add_argument("--level")
    ap.add_argument("--code-col")
    ap.add_argument("--match", choices=["code", "census"], default="code")
    ap.add_argument("--parameter")
    ap.add_argument("--period")
    ap.add_argument("--dimension", default="")
    ap.add_argument("--map", nargs="*", default=[], help="metric=column pairs for --wide")
    ap.add_argument("--encoding", default="utf-8-sig")
    a = ap.parse_args()
    init_db()
    db = SessionLocal()
    cache: dict[tuple, int | None] = {}
    done = missing = 0

    def unit_id(level, code):
        k = (level, code)
        if k not in cache:
            col = AdminUnit.code if a.match == "code" else AdminUnit.census_code
            cache[k] = db.scalar(select(AdminUnit.id).where(AdminUnit.level == level, col == code))
        return cache[k]

    try:
        with open(a.csv, newline="", encoding=a.encoding, errors="replace") as fh:
            for r in csv.DictReader(fh):
                if a.wide:
                    uid = unit_id(a.level, str(r[a.code_col]).strip())
                    if uid is None:
                        missing += 1
                        continue
                    for pair in a.map:
                        metric, col = pair.split("=", 1)
                        upsert_obs(db, unit_id=uid, parameter=a.parameter, metric=metric, period=a.period,
                                   value=to_number(r.get(col)), dimension=a.dimension, source=a.source,
                                   unit=metric_meta(a.parameter, metric).get("unit"))
                        done += 1
                else:
                    uid = unit_id(r["level"], str(r["code"]).strip())
                    if uid is None:
                        missing += 1
                        continue
                    upsert_obs(db, unit_id=uid, parameter=r["parameter"], metric=r["metric"], period=r["period"],
                               value=to_number(r["value"]), dimension=r.get("dimension", "") or "",
                               source=r.get("source") or a.source,
                               unit=r.get("unit") or metric_meta(r["parameter"], r["metric"]).get("unit"))
                    done += 1
                if done % 5000 == 0:
                    db.commit()
        db.commit()
        print(f"loaded {done} values; {missing} rows with unknown unit codes")
        if a.rollup:
            print(rollup(db))
    finally:
        db.close()


if __name__ == "__main__":
    main()
