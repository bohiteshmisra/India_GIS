"""OGD Platform India (data.gov.in) connector.

Every data.gov.in dataset with an API is exposed as
    GET https://api.data.gov.in/resource/{resource_id}?api-key=KEY&format=json&offset=0&limit=500
        [&filters[field]=value ...]
returning {"records": [...], "total": N, ...}.

Because each ministry publishes different column names, the portal does not hard-code
datasets: data/datagov_datasets.json maps a resource ID to a portal parameter, the admin
level, the name/period columns and the metric columns. Add or change datasets there
without touching code.
"""
import json
import logging
from pathlib import Path

from app.config import get_settings
from app.connectors.base import ConnectorError, get_json, http_client

log = logging.getLogger("datagov")
PAGE = 500


def load_datasets(path: str | None = None) -> list[dict]:
    p = Path(path or get_settings().datagov_datasets_file)
    if not p.exists():
        return []
    cfg = json.loads(p.read_text(encoding="utf-8"))
    return [d for d in cfg.get("datasets", []) if d.get("enabled", True)]


def fetch_records(resource_id: str, filters: dict | None = None, max_records: int = 200_000) -> list[dict]:
    s = get_settings()
    if not s.datagov_api_key:
        raise ConnectorError("DATAGOV_API_KEY is not set in .env")
    url = f"{s.datagov_base_url.rstrip('/')}/{resource_id}"
    records: list[dict] = []
    offset = 0
    with http_client() as client:
        while offset < max_records:
            params = {"api-key": s.datagov_api_key, "format": "json", "offset": offset, "limit": PAGE}
            for k, v in (filters or {}).items():
                params[f"filters[{k}]"] = v
            data = get_json(url, params, client=client)
            batch = data.get("records") or []
            records.extend(batch)
            total = int(data.get("total") or 0)
            offset += len(batch)
            if not batch or (total and offset >= total):
                break
    log.info("data.gov.in %s: %s records", resource_id, len(records))
    return records


def to_number(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").strip()
    if s in ("", "NA", "N.A.", "-", "na", "null"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def map_record(rec: dict, ds: dict) -> list[dict]:
    """Turn one source record into portal observations according to the dataset mapping."""
    fm = ds.get("fields", {})
    def f(key):
        col = fm.get(key)
        return rec.get(col) if col else None

    period = f("period") or ds.get("default_period", "")
    dims = [str(f(k)).strip() for k in ("crop", "season") if fm.get(k) and f(k) not in (None, "")]
    rows = []
    for metric, spec in ds.get("metrics", {}).items():
        val = to_number(rec.get(spec["field"]))
        if val is None:
            continue
        val *= float(spec.get("scale", 1))
        rows.append({"state": f("state"), "district": f("district"), "name": f("name"),
                     "period": str(period).strip(), "metric": metric, "value": val,
                     "unit": spec.get("unit"), "dimension": "|".join(dims)})
    return rows
