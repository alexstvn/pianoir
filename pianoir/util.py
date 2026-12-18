"""Small shared helpers: JSON/JSONL IO, a polite cached HTTP client, slugs."""
from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional
from urllib.parse import urlparse

import requests

from . import config


# ------------------------------------------------------------------ JSON IO
def read_json(path: Path, default: Any = None) -> Any:
    path = Path(path)
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Any, indent: Optional[int] = 2) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)
        f.write("\n")


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def index_by_id(rows: Iterable[Dict[str, Any]], key: str = "id") -> Dict[str, Dict[str, Any]]:
    return {r[key]: r for r in rows}


# ------------------------------------------------------------------ text
def fold_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def slugify(s: str, max_len: int = 60) -> str:
    s = fold_accents(s).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:max_len].rstrip("-")


# ------------------------------------------------------------------ HTTP
class PoliteSession:
    """requests.Session with a per-host delay and an on-disk response cache.

    The cache makes every pipeline step re-runnable for free and means the
    TA/professor can reproduce results without hammering IMSLP.
    """

    def __init__(self, delay: float = config.REQUEST_DELAY_SEC, cache_dir: Path = config.CACHE_DIR):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = config.USER_AGENT
        self.delay = delay
        self.cache_dir = Path(cache_dir)
        self._last: Dict[str, float] = {}

    def _wait(self, url: str) -> None:
        host = urlparse(url).netloc
        dt = time.time() - self._last.get(host, 0.0)
        if dt < self.delay:
            time.sleep(self.delay - dt)
        self._last[host] = time.time()

    def _cache_path(self, url: str, params: Optional[dict]) -> Path:
        key = url + "?" + json.dumps(params or {}, sort_keys=True)
        h = hashlib.sha1(key.encode()).hexdigest()
        return self.cache_dir / urlparse(url).netloc / (h + ".json")

    def get_json(self, url: str, params: Optional[dict] = None, use_cache: bool = True) -> Any:
        cp = self._cache_path(url, params)
        if use_cache and cp.exists():
            return json.loads(cp.read_text(encoding="utf-8"))
        for attempt in range(5):
            self._wait(url)
            r = self.s.get(url, params=params, timeout=60)
            if r.status_code in (429, 503):  # rate limited: back off and retry
                wait = float(r.headers.get("Retry-After") or 0) or 5 * 2 ** attempt
                log("  (rate limited by %s, waiting %.0fs)" % (urlparse(url).netloc, wait))
                time.sleep(min(wait, 120))
                continue
            break
        r.raise_for_status()
        data = r.json()
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data

    def get_bytes(self, url: str, **kw) -> requests.Response:
        self._wait(url)
        r = self.s.get(url, timeout=120, **kw)
        r.raise_for_status()
        return r


def log(msg: str) -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ score PDFs
def pdf_path(w: Dict[str, Any]) -> Path:
    """data/pdfs/<id>.pdf; an excerpt (one piece of a set) uses its parent set's PDF."""
    return config.PDF_DIR / ((w.get("pdf_id") or w["id"]) + ".pdf")


def pdf_range(w: Dict[str, Any]) -> Optional[tuple]:
    """0-based inclusive (first, last) page from pdf_pages ("18-19" or "18"); None if unset."""
    m = re.match(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*$", w.get("pdf_pages") or "")
    if not m:
        return None
    a = int(m.group(1)) - 1
    b = int(m.group(2)) - 1 if m.group(2) else a
    return (min(a, b), max(a, b))


def pdf_start(w: Dict[str, Any]) -> Optional[int]:
    """0-based first page of the piece from the seed's pdf_pages ("18-19" or "18"); None if unset."""
    m = re.match(r"\s*(\d+)", w.get("pdf_pages") or "")
    return int(m.group(1)) - 1 if m else None
