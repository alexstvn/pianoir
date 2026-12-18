"""Baseline from the proposal: IMSLP's own site search.

Each query is sent to IMSLP's MediaWiki full-text search; hits are mapped
back onto works in *our* corpus (by page title, after redirects). Works not in
the corpus are ignored, so the baseline is judged on the same collection.
"""
from __future__ import annotations

from . import config
from .imslp import IMSLP
from .search import load_queries
from .util import log, read_jsonl, write_json


def imslp_baseline(depth: int = 50) -> None:
    client = IMSLP()
    works = read_jsonl(config.CORPUS_JSONL)
    by_page = {}  # IMSLP page -> documents; a set's page stands for every annotated piece of it
    for w in works:
        by_page.setdefault(w["imslp_page"], []).append(w["id"])
    results, trec = {}, []
    for q in load_queries():
        hits = client.search(q["query"] + " piano", limit=depth)
        ranked, seen = [], set()
        for h in hits:
            for wid in by_page.get(h["title"], []):
                if wid not in seen:
                    seen.add(wid)
                    ranked.append({"id": wid, "score": float(depth - len(ranked)), "rank": len(ranked) + 1})
        results[q["id"]] = ranked
        trec += ["%s Q0 %s %d %.1f imslp_search" % (q["id"], r["id"], r["rank"], r["score"]) for r in ranked]
        log("  %s: %d corpus hits in top-%d IMSLP results" % (q["id"], len(ranked), depth))
    meta = config.BASELINE_RUNS["imslp_search"]
    write_json(config.RUNS_DIR / "imslp_search.json",
               {"run": "imslp_search", "label": meta["label"], "stage": meta["stage"],
                "fields": {}, "results": results})
    (config.RUNS_DIR / "imslp_search.trec").write_text("\n".join(trec) + "\n", encoding="utf-8")
