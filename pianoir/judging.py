"""Pooling and relevance judgments.

Workflow per evidence stage (metadata -> wikipedia -> multimodal -> combined):
  1. python -m pianoir pool --stage metadata   -> data/judgments/pool_metadata.csv
  2. fill in `grade` (1-3) and `justification`   (spreadsheet, or `judge` below)
  3. python -m pianoir import-judgments data/judgments/pool_B.csv
                                               -> data/qrels/qrels.json (+ qrels.trec)

Re-pooling at a later stage keeps every existing judgment and only
adds *new* (query, work) pairs with a blank grade -- so you never re-judge,
and you can report how many new documents each stage surfaced.
"""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path
from typing import Dict, List, Optional

from . import config
from .util import log, read_json, read_jsonl, write_json

POOL_COLUMNS = ["query_id", "query", "category", "work_id", "title", "composer", "era",
                "imslp_url", "wikipedia_url", "found_by", "new_in_this_pool",
                "grade", "justification", "description_check", "evidence_used"]

GRADE_HELP = """Grades:
  3 = very relevant
  2 = somewhat relevant
  1 = not relevant"""


def load_qrels() -> Dict[str, Dict[str, Dict]]:
    return read_json(config.QRELS_JSON, {})


def save_qrels(qrels: Dict) -> None:
    write_json(config.QRELS_JSON, qrels)
    lines = ["%s 0 %s %d" % (q, w, j["grade"]) for q in sorted(qrels) for w, j in sorted(qrels[q].items())]
    (config.QRELS_JSON.with_suffix(".trec")).write_text("\n".join(lines) + "\n", encoding="utf-8")


def _run_files(names: Optional[List[str]], stage: Optional[str]) -> List[Dict]:
    out = []
    for p in sorted(config.RUNS_DIR.glob("*.json")):
        r = read_json(p)
        if names and r["run"] not in names:
            continue
        if r["stage"] not in config.STAGES:
            continue  # a stale run file from a stage that no longer exists
        if stage and config.STAGES.index(r["stage"]) > config.STAGES.index(stage):
            continue  # pool at stage X includes runs from X and every earlier stage
        out.append(r)
    return out


def first_pooled_stage(depth=None) -> Dict[tuple, str]:
    """(query_id, work_id) -> the earliest evidence stage whose runs put it in the top `depth`.
    A judgment is labelled with this stage whatever pool it was graded from, so
    "how many new works did each stage surface" stays correct."""
    depth = depth or config.POOL_DEPTH
    out: Dict[tuple, str] = {}
    for r in _run_files(None, None):
        for qid, hits in r["results"].items():
            for h in hits[:depth]:
                k = (qid, h["id"])
                if k not in out or config.STAGES.index(r["stage"]) < config.STAGES.index(out[k]):
                    out[k] = r["stage"]
    return out


def pool_rows(names=None, stage=None, depth=None) -> List[Dict]:
    """(query, work) pairs from the top `depth` of every run at `stage` and earlier."""
    depth = depth or config.POOL_DEPTH
    runs = _run_files(names, stage)
    if not runs:
        raise SystemExit("No runs found -- run `python -m pianoir search` first.")
    from .search import load_queries
    queries = {q["id"]: q for q in load_queries()}
    works = {w["id"]: w for w in read_jsonl(config.CORPUS_JSONL)}
    wiki = {r["id"]: r for r in read_jsonl(config.ENRICH_DIR / "wikipedia.jsonl")}
    qrels = load_qrels()
    pool: Dict[tuple, List[str]] = {}
    for r in runs:
        for qid, hits in r["results"].items():
            for h in hits[:depth]:
                pool.setdefault((qid, h["id"]), []).append("%s#%d" % (r["run"], h["rank"]))
    rows = []
    for (qid, wid), found in pool.items():
        if qid not in queries or wid not in works:
            continue
        w, q = works[wid], queries[qid]
        j = qrels.get(qid, {}).get(wid, {})
        wurl = ((wiki.get(wid) or {}).get("work") or {}).get("url", "")
        rows.append({
            "query_id": qid, "query": q["query"], "category": q.get("category", ""),
            "work_id": wid, "title": w["title"], "composer": w["composer"], "era": w.get("era", ""),
            "imslp_url": w["imslp_url"], "wikipedia_url": wurl,
            "found_by": " ".join(found), "new_in_this_pool": "" if j else "yes",
            "grade": j.get("grade", ""), "justification": j.get("justification", ""),
            "description_check": j.get("description_check", ""),
            "evidence_used": j.get("evidence_used", ""),
        })
    best = lambda r: min(int(x.split("#")[1]) for x in r["found_by"].split())
    rows.sort(key=lambda r: (r["query_id"], best(r)))
    return rows


def build_pool(names=None, stage=None, depth=None, name=None) -> Path:
    rows = pool_rows(names, stage, depth)
    runs = _run_files(names, stage)
    out = config.JUDGMENTS_DIR / (name or "pool_%s.csv" % (stage or "all"))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        wtr = csv.DictWriter(f, fieldnames=POOL_COLUMNS)
        wtr.writeheader()
        wtr.writerows(rows)
    new = sum(1 for r in rows if r["new_in_this_pool"])
    log("Pool: %d (query, work) pairs from %d runs, %d need judging -> %s" % (len(rows), len(runs), new, out))
    return out


def import_judgments(paths: List[str], stage_label: str = "") -> None:
    qrels = load_qrels()
    added = 0
    for p in paths:
        with open(p, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                g = (r.get("grade") or "").strip()
                if not g:
                    continue
                g = int(float(g))
                if not config.GRADE_MIN <= g <= config.GRADE_MAX:
                    raise SystemExit("grade %s out of range in %s (%s/%s)" % (g, p, r["query_id"], r["work_id"]))
                prev = qrels.setdefault(r["query_id"], {}).get(r["work_id"])
                qrels[r["query_id"]][r["work_id"]] = {
                    "grade": g,
                    "justification": r.get("justification", "").strip(),
                    "description_check": (r.get("description_check") or "").strip(),
                    "evidence_used": r.get("evidence_used", "").strip(),
                    "first_judged_in": (prev or {}).get("first_judged_in") or Path(p).stem,
                    "date": (prev or {}).get("date") or dt.date.today().isoformat(),
                }
                added += prev is None
    save_qrels(qrels)
    log("qrels: %d judged pairs total (%d new) -> %s" % (sum(len(v) for v in qrels.values()), added, config.QRELS_JSON))


def interactive_judge(pool_csv: str, only_query: Optional[str] = None) -> None:
    """Terminal judging loop; saves after every answer. Enter=skip, q=quit."""
    path = Path(pool_csv)
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    works = {w["id"]: w for w in read_jsonl(config.CORPUS_JSONL)}
    from .search import load_queries
    queries = {q["id"]: q for q in load_queries()}
    log(GRADE_HELP)
    todo = [r for r in rows if not r["grade"] and (not only_query or r["query_id"] == only_query)]
    log("%d unjudged rows\n" % len(todo))
    last_q = None
    for r in todo:
        if r["query_id"] != last_q:
            q = queries.get(r["query_id"], {})
            log("=" * 78 + "\n%s  %s\nNARRATIVE: %s\n" % (r["query_id"], r["query"], q.get("narrative", "")))
            last_q = r["query_id"]
        w = works.get(r["work_id"], {})
        log("-- %s — %s  [%s, %s]" % (w.get("title"), w.get("composer"), w.get("era"), w.get("year")))
        log("   movements: %s" % (w.get("movements") or "")[:200])
        log("   IMSLP: %s" % r["imslp_url"])
        if r["wikipedia_url"]:
            log("   Wikipedia: %s" % r["wikipedia_url"])
        g = input("   grade 1-3 (Enter skip, q quit): ").strip()
        if g.lower() == "q":
            break
        if not g:
            continue
        r["grade"] = g
        r["justification"] = input("   justification: ").strip()
        r["evidence_used"] = input("   evidence used (imslp/score/wiki/listening/...): ").strip()
        with path.open("w", encoding="utf-8", newline="") as f:
            wtr = csv.DictWriter(f, fieldnames=POOL_COLUMNS)
            wtr.writeheader()
            wtr.writerows(rows)
    log("\nSaved %s. Run: python -m pianoir import-judgments %s" % (path, path))
