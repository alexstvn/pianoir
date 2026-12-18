"""Run every query through every runnable BM25F configuration.

Output per run:
  data/runs/<run>.json   {"run", "label", "stage", "fields", "results": {qid: [{id, score, rank}]}}
  data/runs/<run>.trec   standard TREC run format (works with trec_eval / ir_measures)
"""
from __future__ import annotations

from typing import Dict, List, Optional

from . import config
from .bm25 import BM25F
from .fields import available_fields, build_docs
from .util import log, read_json, read_jsonl, write_json

RESULTS_PER_QUERY = 50


def load_queries() -> List[Dict]:
    return read_json(config.QUERIES_JSON, {"queries": []})["queries"]


def runnable(run_cfg: Dict, have: set) -> bool:
    return all(f in have for f in run_cfg["fields"])


def select_runs(names: Optional[List[str]], stage: Optional[str], have: set) -> List[str]:
    names = names or list(config.RUNS)
    out = []
    for n in names:
        cfg = config.RUNS[n]
        if stage and cfg["stage"] != stage:
            continue
        if not runnable(cfg, have):
            missing = [f for f in cfg["fields"] if f not in have]
            log("  skip %-22s (missing fields: %s)" % (n, ", ".join(missing)))
            continue
        out.append(n)
    return out


def run_search(names: Optional[List[str]] = None, stage: Optional[str] = None) -> List[str]:
    docs = build_docs()
    if not docs:
        raise SystemExit("Corpus is empty -- run `python -m pianoir gather` first.")
    queries = load_queries()
    done = []
    for name in select_runs(names, stage, available_fields(docs)):
        cfg = config.RUNS[name]
        index = BM25F(docs, cfg["fields"])
        results = {}
        trec = []
        for q in queries:
            hits = index.search(q["query"], k=RESULTS_PER_QUERY)
            results[q["id"]] = []
            for rank, (d, s) in enumerate(hits, 1):
                results[q["id"]].append({"id": d, "score": round(s, 4), "rank": rank,
                                         "explain": index.explain(d, q["query"]) if rank <= 10 else None})
                trec.append("%s Q0 %s %d %.4f %s" % (q["id"], d, rank, s, name))
        write_json(config.RUNS_DIR / (name + ".json"),
                   {"run": name, "label": cfg["label"], "stage": cfg["stage"],
                    "fields": cfg["fields"], "results": results})
        (config.RUNS_DIR / (name + ".trec")).write_text("\n".join(trec) + "\n", encoding="utf-8")
        log("  ran %-22s %d queries" % (name, len(queries)))
        done.append(name)
    return done


def adhoc(query: str, names: Optional[List[str]] = None, k: int = 10) -> None:
    works = {w["id"]: w for w in read_jsonl(config.CORPUS_JSONL)}
    docs = build_docs(list(works.values()))
    for name in select_runs(names, None, available_fields(docs)):
        idx = BM25F(docs, config.RUNS[name]["fields"])
        log("\n== %s  (%s)" % (name, config.RUNS[name]["label"]))
        for rank, (d, s) in enumerate(idx.search(query, k), 1):
            w = works[d]
            log("%2d. %6.3f  %-40s %s" % (rank, s, w["title"][:40], w["composer"]))


def print_status() -> None:
    works = read_jsonl(config.CORPUS_JSONL)
    docs = build_docs(works)
    have = available_fields(docs) if docs else set()
    qrels = read_json(config.QRELS_JSON, {})
    pdfs = list(config.PDF_DIR.glob("*.pdf"))
    log("corpus works      : %d" % len(works))
    log("queries           : %d" % len(load_queries()))
    log("judged pairs      : %d" % sum(len(v) for v in qrels.values()))
    log("PDFs on disk      : %d" % len(pdfs))
    log("fields available  : %s" % ", ".join(sorted(have)))
    for st in config.STAGES:
        runs = [n for n, c in config.RUNS.items() if c["stage"] == st]
        ok = [n for n in runs if runnable(config.RUNS[n], have)]
        log("stage %-10s runs ready: %d/%d  %s" % (st, len(ok), len(runs), ", ".join(ok)))
