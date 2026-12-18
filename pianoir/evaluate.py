"""Evaluation over graded qrels (1-3).

Metrics (per query, then macro-averaged per run and per query category):
  P@k        binary precision, relevant = grade >= RELEVANT_THRESHOLD
  nDCG@k     graded; gain = 2^(grade-1) - 1, ideal ranking from all judged docs
  AP         binary average precision over the run's full list (relative recall)
  RR         reciprocal rank of the first relevant doc
  judged@k   fraction of top-k that has a judgment -- reported because
             unjudged docs count as non-relevant, which penalises runs whose
             results were not in the pool (important when comparing evidence stages)
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Dict, List, Optional

from . import config
from .search import load_queries
from .util import log, read_json, write_json


def gain(grade: int) -> float:
    return 2 ** (grade - 1) - 1


def dcg(grades: List[int]) -> float:
    return sum(gain(g) / math.log2(i + 2) for i, g in enumerate(grades))


def per_query(ranked: List[str], judged: Dict[str, int], ks=config.EVAL_CUTOFFS) -> Dict[str, float]:
    rel = {d for d, g in judged.items() if g >= config.RELEVANT_THRESHOLD}
    grades = [judged.get(d, config.GRADE_MIN) for d in ranked]
    ideal = sorted(judged.values(), reverse=True)
    m = {}
    for k in ks:
        top = ranked[:k]
        m["P@%d" % k] = sum(d in rel for d in top) / k
        idcg = dcg(ideal[:k])
        m["nDCG@%d" % k] = dcg(grades[:k]) / idcg if idcg else 0.0
        m["judged@%d" % k] = (sum(d in judged for d in top) / len(top)) if top else 0.0
    hits, ap = 0, 0.0
    rr = 0.0
    for i, d in enumerate(ranked, 1):
        if d in rel:
            hits += 1
            ap += hits / i
            if not rr:
                rr = 1 / i
    m["AP"] = ap / len(rel) if rel else 0.0
    m["RR"] = rr
    m["n_relevant"] = len(rel)
    return m


def _mean(rows: List[Dict[str, float]]) -> Dict[str, float]:
    if not rows:
        return {}
    return {k: round(sum(r[k] for r in rows) / len(rows), 4) for k in rows[0]}


def evaluate_all(names: Optional[List[str]] = None) -> Dict:
    qrels_full = read_json(config.QRELS_JSON, {})
    qrels = {q: {d: j["grade"] for d, j in v.items()} for q, v in qrels_full.items()}
    if not qrels:
        raise SystemExit("No judgments yet -- pool, judge, then import-judgments.")
    queries = {q["id"]: q for q in load_queries()}
    summary = {"runs": {}, "relevant_threshold": config.RELEVANT_THRESHOLD,
               "n_judged_queries": len(qrels)}
    for p in sorted(config.RUNS_DIR.glob("*.json")):
        run = read_json(p)
        if names and run["run"] not in names:
            continue
        if run["stage"] not in config.STAGES:
            continue
        per_q, by_cat = {}, defaultdict(list)
        for qid, judged in qrels.items():
            if qid not in queries:
                continue
            ranked = [h["id"] for h in run["results"].get(qid, [])]
            m = per_query(ranked, judged)
            per_q[qid] = {k: round(v, 4) for k, v in m.items()}
            by_cat[queries[qid].get("category", "uncategorized")].append(m)
        summary["runs"][run["run"]] = {
            "label": run["label"], "stage": run["stage"],
            "mean": _mean(list(per_q.values())),
            "by_category": {c: _mean(v) for c, v in by_cat.items()},
            "per_query": per_q,
        }
    write_json(config.EVAL_DIR / "summary.json", summary)
    _print_table(summary)
    _write_markdown(summary)
    return summary


COLS = ["P@5", "P@10", "nDCG@5", "nDCG@10", "AP", "RR", "judged@10"]


def _print_table(s: Dict) -> None:
    log("\n%-22s %-10s " % ("run", "stage") + " ".join("%8s" % c for c in COLS))
    for name, r in s["runs"].items():
        log("%-22s %-10s " % (name, r["stage"]) + " ".join("%8.3f" % r["mean"].get(c, 0) for c in COLS))
    log("\n(written to %s)" % (config.EVAL_DIR / "summary.json"))


def _write_markdown(s: Dict) -> None:
    lines = ["| run | stage | " + " | ".join(COLS) + " |", "|" + "---|" * (len(COLS) + 2)]
    for name, r in s["runs"].items():
        lines.append("| %s | %s | " % (name, r["stage"]) + " | ".join("%.3f" % r["mean"].get(c, 0) for c in COLS) + " |")
    cats = sorted({c for r in s["runs"].values() for c in r["by_category"]})
    for c in cats:
        lines += ["", "**Category: %s** (nDCG@10)" % c, "", "| run | nDCG@10 | P@10 |", "|---|---|---|"]
        for name, r in s["runs"].items():
            m = r["by_category"].get(c, {})
            lines.append("| %s | %.3f | %.3f |" % (name, m.get("nDCG@10", 0), m.get("P@10", 0)))
    (config.EVAL_DIR / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
