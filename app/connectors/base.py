"""Shared HTTP client with retries, timeout and optional corporate proxy."""
import logging
import time

import httpx

from app.config import get_settings

log = logging.getLogger("connectors")


class ConnectorError(RuntimeError):
    pass


def http_client() -> httpx.Client:
    s = get_settings()
    kwargs = {"timeout": s.http_timeout_seconds, "follow_redirects": True,
              "headers": {"User-Agent": "India-GIS-Portal/1.0"}}
    if s.http_proxy:
        kwargs["proxy"] = s.http_proxy
    return httpx.Client(**kwargs)


def get_json(url: str, params: dict | list | None = None, retries: int = 3, backoff: float = 1.5,
             client: httpx.Client | None = None):
    own = client is None
    client = client or http_client()
    try:
        last: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                r = client.get(url, params=params)
                if r.status_code == 429 or r.status_code >= 500:
                    raise ConnectorError(f"HTTP {r.status_code} from {url}")
                if r.status_code >= 400:  # client error: retrying will not help
                    raise ConnectorError(f"HTTP {r.status_code} from {url}: {r.text[:200]}")
                return r.json()
            except (httpx.HTTPError, ConnectorError, ValueError) as e:
                last = e
                if isinstance(e, ConnectorError) and "HTTP 4" in str(e) and "HTTP 429" not in str(e):
                    break
                log.warning("GET %s failed (attempt %s/%s): %s", url, attempt, retries, e)
                if attempt < retries:
                    time.sleep(backoff ** attempt)
        raise ConnectorError(str(last))
    finally:
        if own:
            client.close()
