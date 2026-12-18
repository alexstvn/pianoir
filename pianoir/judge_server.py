"""Local judging app:  python -m pianoir judge-ui   ->  http://127.0.0.1:8765

Three tabs, all saving straight into the project files (no CSV round-trip):
  Relevance     grade pooled (query, work) pairs 1-3     -> data/qrels/qrels.json (+ .trec)
  Descriptions  rate the model's descriptions, sighted vs blind, next to the pages it saw
                                                           -> data/judgments/mm_review.json (+ .csv)
  Rankings      every run's top 10 per query, coloured by your grades, with live P@10 / nDCG@10

Runs only on your machine (binds to 127.0.0.1) and uses only the standard library plus
pypdfium2 for rendering score pages. It is not part of the GitHub Pages site because it
writes files.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict
from urllib.parse import unquote, urlparse

from . import config
from .judging import first_pooled_stage, load_qrels, pool_rows, save_qrels
from .pdfs import first_music_page, render_page
from .search import load_queries
from .util import log, pdf_path, pdf_start, read_json, read_jsonl, write_json

STATIC = Path(__file__).resolve().parent / "judge_static"
MM_REVIEW_JSON = config.JUDGMENTS_DIR / "mm_review.json"
FIRST_PAGES_CACHE = config.CACHE_DIR / "first_music_pages.json"
RUBRIC = ["accuracy", "specificity", "hallucination", "notes"]

_lock = threading.Lock()
_pdf_lock = threading.Lock()  # pdfium is not thread-safe: one render at a time
_works: Dict[str, Dict] = {}


def _first_pages() -> Dict[str, int]:
    """Page to open each document at: the piece's pdf_pages (excerpts), else the first music page."""
    cache = read_json(FIRST_PAGES_CACHE, {})   # keyed by PDF file id
    changed = False
    out = {}
    for wid, w in _works.items():
        start = pdf_start(w)
        if start is not None:
            out[wid] = start
            continue
        pdf, key = pdf_path(w), pdf_path(w).stem
        if key not in cache and pdf.exists():
            cache[key] = first_music_page(pdf)
            changed = True
        out[wid] = cache.get(key, 0)
    if changed:
        write_json(FIRST_PAGES_CACHE, cache)
    return out


def _state() -> Dict:
    qfile = read_json(config.QUERIES_JSON, {})
    wiki = {r["id"]: r for r in read_jsonl(config.ENRICH_DIR / "wikipedia.jsonl")}
    mm = {p.stem: {r["id"]: r for r in read_jsonl(p)} for p in sorted(config.ENRICH_DIR.glob("mm_*.jsonl"))}
    first = _first_pages()
    works = {}
    for wid, w in _works.items():
        wk = (wiki.get(wid) or {}).get("work") or {}
        works[wid] = {
            "title": w["title"], "composer": w["composer"], "era": w.get("era", ""), "key": w.get("key", ""),
            "year": w.get("year", ""), "opus": w.get("opus", ""), "movements": w.get("movements", ""),
            "tags": w.get("tags", []), "imslp_url": w["imslp_url"],
            "download_page": (w.get("score") or {}).get("download_page", ""),
            "wiki_url": wk.get("url", ""), "wiki_extract": (wk.get("extract") or "")[:1500],
            "role": w.get("role", "work"), "pdf_pages": w.get("pdf_pages", ""), "pdf_id": w.get("pdf_id", ""),
            "has_pdf": pdf_path(w).exists(), "first_page": first.get(wid, 0),
            "part_of": w.get("part_of_title", ""), "pages_unset": pdf_start(w) is None,
            "thumb": ("/thumbs/%s.jpg" % wid) if (config.THUMBS_DIR / (wid + ".jpg")).exists() else "",
            "mm": {n: {"model": r[wid].get("model"), "blind": r[wid].get("blind"), "description": r[wid]["description"],
                       "pages": r[wid].get("pages") or [first.get(wid, 0) + 1, first.get(wid, 0) + 2]}
                   for n, r in mm.items() if wid in r},
        }
    runs = []
    for p in sorted(config.RUNS_DIR.glob("*.json")):
        r = read_json(p)
        if r.get("stage") not in config.STAGES:
            continue
        label = config.RUNS.get(r["run"], config.BASELINE_RUNS.get(r["run"], {})).get("label", r["run"])
        runs.append({"run": r["run"], "stage": r["stage"], "label": label,
                     "results": {q: [h["id"] for h in hits[:20]] for q, hits in r["results"].items()}})
    order = list(config.BASELINE_RUNS) + list(config.RUNS)
    runs.sort(key=lambda r: (config.STAGES.index(r["stage"]), order.index(r["run"]) if r["run"] in order else 99))
    pools = {}
    for st in config.STAGES:
        try:
            pools[st] = [[r["query_id"], r["work_id"], r["found_by"]] for r in pool_rows(stage=st)]
        except SystemExit:
            pools[st] = []
    return {
        "queries": qfile.get("queries", []), "grade_scale": qfile.get("grade_scale", {}),
        "stages": config.STAGES, "pool_depth": config.POOL_DEPTH,
        "relevant_threshold": config.RELEVANT_THRESHOLD, "grade_max": config.GRADE_MAX,
        "runs": runs, "pools": pools, "works": works, "qrels": load_qrels(),
        "mm_review": read_json(MM_REVIEW_JSON, {}), "rubric": RUBRIC,
    }


def _save_judgment(b: Dict) -> Dict:
    qid, wid = b["query_id"], b["work_id"]
    if wid not in _works or qid not in {q["id"] for q in load_queries()}:
        raise ValueError("unknown query or work")
    with _lock:
        qrels = load_qrels()
        if b.get("grade") in (None, ""):
            qrels.get(qid, {}).pop(wid, None)
        else:
            g = int(b["grade"])
            if not config.GRADE_MIN <= g <= config.GRADE_MAX:
                raise ValueError("grade out of range")
            prev = qrels.setdefault(qid, {}).get(wid) or {}
            qrels[qid][wid] = {
                "grade": g,
                "justification": str(b.get("justification", "")).strip(),
                "description_check": str(b.get("description_check", "")).strip(),
                "evidence_used": str(b.get("evidence_used", "")).strip(),
                # the stage that first pooled this pair, not the dropdown the grade was given from
                "first_judged_in": prev.get("first_judged_in") or "judge-ui:%s" % (
                    first_pooled_stage().get((qid, wid)) or "outside-pool"),
                "date": prev.get("date") or dt.date.today().isoformat(),
            }
        save_qrels(qrels)
        return qrels


def _page_count(wid: str) -> int:
    import pypdfium2 as pdfium
    with _pdf_lock:
        pdf = pdfium.PdfDocument(str(pdf_path(_works[wid])))
        try:
            return len(pdf)
        finally:
            pdf.close()


def _save_pdf_pages(b: Dict) -> Dict:
    """Write a document's pdf_pages to the seed CSV and the corpus, so it takes effect at once."""
    from .gather import read_seed, write_seed
    from .util import write_jsonl
    wid, pages = b["work_id"], str(b.get("pdf_pages", "")).strip()
    if wid not in _works:
        raise ValueError("unknown document")
    if not pages and _works[wid].get("role") == "excerpt":
        raise ValueError("a piece of a set needs its pages")
    if pages and not re.fullmatch(r"\d+(-\d+)?", pages):
        raise ValueError("pages must look like 18 or 18-19")
    with _lock:
        rows = read_seed(include_disabled=True)
        for r in rows:
            if r["id"] == wid:
                r["pdf_pages"] = pages
        write_seed(rows)
        docs = read_jsonl(config.CORPUS_JSONL)
        for d in docs:
            if d["id"] == wid:
                d["pdf_pages"] = pages
        write_jsonl(config.CORPUS_JSONL, docs)
        _works[wid]["pdf_pages"] = pages
        thumb = config.THUMBS_DIR / (wid + ".jpg")  # re-render from the new first page (`thumbs`)
        if thumb.exists():
            thumb.unlink()
    return {"work_id": wid, "pdf_pages": pages}


def _save_review(b: Dict) -> Dict:
    wid = b["work_id"]
    if wid not in _works:
        raise ValueError("unknown work")
    with _lock:
        rev = read_json(MM_REVIEW_JSON, {})
        rev[wid] = {"reviews": b.get("reviews", {}), "preferred": b.get("preferred", ""),
                    "notes": str(b.get("notes", "")).strip(), "date": dt.date.today().isoformat()}
        write_json(MM_REVIEW_JSON, rev)
        _write_review_csv(rev)
        return rev


def _write_review_csv(rev: Dict) -> None:
    names = sorted({n for r in rev.values() for n in r.get("reviews", {})})
    with MM_REVIEW_JSON.with_suffix(".csv").open("w", encoding="utf-8", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["work_id", "title", "composer"] + ["%s_%s" % (n, k) for n in names for k in RUBRIC]
                    + ["preferred", "notes", "date"])
        for wid in sorted(rev):
            r, w = rev[wid], _works.get(wid, {})
            row = [wid, w.get("title", ""), w.get("composer", "")]
            for n in names:
                row += [r.get("reviews", {}).get(n, {}).get(k, "") for k in RUBRIC]
            wr.writerow(row + [r.get("preferred", ""), r.get("notes", ""), r.get("date", "")])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _file(self, base: Path, rel: str) -> None:
        p = (base / rel).resolve()
        if base.resolve() not in p.parents or not p.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".jpg": "image/jpeg", ".png": "image/png",
                 ".pdf": "application/pdf"}.get(p.suffix, "application/octet-stream")
        self._send(200, p.read_bytes(), ctype)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        try:
            if path in ("/", "/index.html"):
                return self._file(STATIC, "index.html")
            if path == "/api/state":
                return self._json(_state())
            m = re.fullmatch(r"/page/([a-z0-9-]+)/(\d+)\.png", path)
            if m and m.group(1) in _works:
                with _pdf_lock:
                    img = render_page(pdf_path(_works[m.group(1)]), int(m.group(2)), scale=1.6)
                if img is None:
                    return self._send(404, b"no such page", "text/plain")
                buf = io.BytesIO()
                img.convert("L").save(buf, "PNG")
                return self._send(200, buf.getvalue(), "image/png")
            m = re.fullmatch(r"/api/pagecount/([a-z0-9-]+)", path)
            if m and m.group(1) in _works:
                return self._json({"pages": _page_count(m.group(1)) if pdf_path(_works[m.group(1)]).exists() else 0})
            m = re.fullmatch(r"/thumbpage/([a-z0-9-]+)/(\d+)\.jpg", path)
            if m and m.group(1) in _works:
                with _pdf_lock:
                    img = render_page(pdf_path(_works[m.group(1)]), int(m.group(2)), scale=0.45)
                if img is None:
                    return self._send(404, b"no such page", "text/plain")
                buf = io.BytesIO()
                img.convert("L").save(buf, "JPEG", quality=70)
                return self._send(200, buf.getvalue(), "image/jpeg")
            m = re.fullmatch(r"/pdf/([a-z0-9-]+)\.pdf", path)
            if m and m.group(1) in _works:
                return self._file(config.PDF_DIR, pdf_path(_works[m.group(1)]).name)
            if path.startswith("/static/"):
                return self._file(STATIC, path[len("/static/"):])
            if path.startswith("/assets/"):
                return self._file(config.SITE_DIR / "assets", path[len("/assets/"):])
            if path.startswith("/thumbs/"):
                return self._file(config.THUMBS_DIR, path[len("/thumbs/"):])
            self._send(404, b"not found", "text/plain")
        except Exception as e:  # show the reason in the browser console
            self._json({"error": str(e)}, 500)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if path == "/api/judge":
                return self._json({"qrels": _save_judgment(b)})
            if path == "/api/pdf_pages":
                return self._json(_save_pdf_pages(b))
            if path == "/api/mm_review":
                return self._json({"mm_review": _save_review(b)})
            self._send(404, b"not found", "text/plain")
        except (ValueError, KeyError) as e:
            self._json({"error": str(e)}, 400)


def serve(port: int = 8765, open_browser: bool = True) -> None:
    _works.update({w["id"]: w for w in read_jsonl(config.CORPUS_JSONL)})
    log("Finding the first music page of each PDF (cached after the first start)...")
    _first_pages()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = "http://127.0.0.1:%d/" % port
    log("Judging app at %s  (Ctrl+C to stop)\n  grades  -> %s\n  reviews -> %s"
        % (url, config.QRELS_JSON, MM_REVIEW_JSON))
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log("\nstopped")
