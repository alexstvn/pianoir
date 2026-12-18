"""Export everything the static site needs into docs/data/.

The site (GitHub Pages, folder /docs) never calls Python: it reads these JSON
files, so the TA/professor can browse results with no setup, and the
"Explore" tab re-implements BM25F in JS over the same fields.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import List

from . import config
from .fields import available_fields, build_docs
from .gather import read_seed, write_seed
from .search import load_queries, runnable
from .util import log, read_json, read_jsonl, write_json, write_jsonl

SITE_TOP_K = 15
MAX_FIELD_CHARS = 20000


def export_site() -> None:
    works = read_jsonl(config.CORPUS_JSONL)
    docs = build_docs(works)
    wiki = {r["id"]: r for r in read_jsonl(config.ENRICH_DIR / "wikipedia.jsonl")}
    mm = {p.stem: {r["id"]: r for r in read_jsonl(p)} for p in config.ENRICH_DIR.glob("mm_*.jsonl")}

    cards = []
    for w in works:
        s = w.get("score") or {}
        wk = (wiki.get(w["id"]) or {}).get("work") or {}
        thumb = config.THUMBS_DIR / (w["id"] + ".jpg")
        cards.append({
            "id": w["id"], "title": w["title"], "composer": w["composer"], "opus": w.get("opus", ""),
            "key": w.get("key", ""), "year": w.get("year", ""), "era": w.get("era", ""),
            "era_bucket": w.get("era_bucket", ""), "movements": w.get("movements", ""),
            "imslp_url": w["imslp_url"], "thumb": ("thumbs/%s.jpg" % w["id"]) if thumb.exists() else "",
            "score": {k: s.get(k) for k in ("file_index", "description", "pages", "downloads",
                                             "editor", "publisher", "download_page", "preview_url")},
            "wiki": {"title": wk.get("title", ""), "url": wk.get("url", ""), "match": wk.get("match", "none"),
                     "snippet": (wk.get("extract") or "")[:320]} if w["id"] in wiki else None,
            "mm": {n: {"model": rows[w["id"]]["model"], "summary": rows[w["id"]]["description"].get("summary", "")}
                   for n, rows in mm.items() if w["id"] in rows},
            "fields": {f: t[:MAX_FIELD_CHARS] for f, t in docs[w["id"]].items() if t},
        })

    runs = {}
    for p in sorted(config.RUNS_DIR.glob("*.json")):
        r = read_json(p)
        runs[r["run"]] = {"label": r["label"], "stage": r["stage"], "fields": r["fields"],
                          "results": {q: hits[:SITE_TOP_K] for q, hits in r["results"].items()}}

    have = available_fields(docs) if docs else set()
    meta = {
        "generated": dt.datetime.now().isoformat(timespec="minutes"),
        "n_works": len(works), "n_queries": len(load_queries()),
        "n_judged": sum(len(v) for v in read_json(config.QRELS_JSON, {}).values()),
        "n_with_wiki": sum(1 for r in wiki.values() if r["work"]["match"] != "none"),
        "mm_models": sorted(mm),
        "stages": config.STAGES,
        "run_configs": {n: dict(c, ready=runnable(c, have)) for n, c in config.RUNS.items()},
        "relevant_threshold": config.RELEVANT_THRESHOLD,
        "bm25": {"k1": config.BM25_K1, "b": config.BM25_B},
    }
    out = config.SITE_DATA
    write_json(out / "works.json", cards, indent=None)
    write_json(out / "queries.json", read_json(config.QUERIES_JSON, {"queries": []}))
    write_json(out / "runs.json", runs, indent=None)
    write_json(out / "qrels.json", read_json(config.QRELS_JSON, {}))
    write_json(out / "eval.json", read_json(config.EVAL_DIR / "summary.json", {}))
    write_json(out / "meta.json", meta)
    size = sum(f.stat().st_size for f in out.glob("*.json")) / 1e6
    log("Site data: %d works, %d runs, %.1f MB -> %s" % (len(cards), len(runs), size, out))


def add_records(paths: List[str]) -> None:
    """Merge JSON exported from the site's 'Add a score' tab into seed + corpus."""
    seed = read_seed()
    seed_ids = {r["id"] for r in seed}
    corpus = {w["id"]: w for w in read_jsonl(config.CORPUS_JSONL)}
    for p in paths:
        obj = json.loads(Path(p).read_text(encoding="utf-8"))
        rec = obj["record"]
        wid = rec["id"]
        if wid not in seed_ids:
            seed.append(obj.get("seed") or {"id": wid, "composer": rec["composer"], "query": rec["title"],
                                            "imslp_page": rec["imslp_page"], "era_bucket": rec.get("era_bucket", "")})
            seed_ids.add(wid)
        corpus[wid] = rec
        log("  added %s (%s)" % (wid, rec["imslp_page"]))
        pdf = Path(p).with_suffix(".pdf")
        if pdf.exists():
            target = config.PDF_DIR / (wid + ".pdf")
            target.write_bytes(pdf.read_bytes())
            log("    paired PDF -> %s" % target)
    write_seed(seed)
    order = [r["id"] for r in seed]
    write_jsonl(config.CORPUS_JSONL, [corpus[i] for i in order if i in corpus])
    log("Re-run `python -m pianoir gather --only <id>` to refresh from IMSLP if needed.")
