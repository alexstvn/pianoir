"""BM25F implemented from scratch (no external IR library).

For each document d and query term t:

    tf~(t,d) = sum_f  w_f * tf(t,d,f) / (1 - b + b * len(d,f) / avglen_f)
    score   += idf(t) * tf~ / (k1 + tf~)
    idf(t)   = ln(1 + (N - df + 0.5) / (df + 0.5))

With a single field of weight 1 this is exactly Okapi BM25. Field weights
let one run boost titles while still searching Wikipedia text, etc.
`explain()` returns per-term/per-field contributions for the report.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Dict, List, Tuple

from . import config
from .text import tokenize


class BM25F:
    def __init__(self, docs: Dict[str, Dict[str, str]], weights: Dict[str, float],
                 k1: float = config.BM25_K1, b: float = config.BM25_B):
        """docs: {doc_id: {field: text}}; weights: {field: weight}."""
        self.k1, self.b, self.w = k1, b, weights
        self.ids = list(docs)
        self.tf: Dict[str, Dict[str, Counter]] = {}
        self.len: Dict[str, Dict[str, int]] = {}
        tot = defaultdict(int)
        df = Counter()
        for d, fields in docs.items():
            self.tf[d], self.len[d] = {}, {}
            seen = set()
            for f in weights:
                toks = tokenize(fields.get(f, ""))
                self.tf[d][f] = Counter(toks)
                self.len[d][f] = len(toks)
                tot[f] += len(toks)
                seen.update(toks)
            df.update(seen)
        n = max(len(self.ids), 1)
        self.avg = {f: (tot[f] / n) or 1.0 for f in weights}
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def _tf_tilde(self, d: str, t: str) -> Tuple[float, Dict[str, float]]:
        parts = {}
        for f, w in self.w.items():
            c = self.tf[d][f].get(t, 0)
            if c:
                norm = 1 - self.b + self.b * self.len[d][f] / self.avg[f]
                parts[f] = w * c / norm
        return sum(parts.values()), parts

    def score(self, d: str, q_toks: List[str]) -> float:
        s = 0.0
        for t in q_toks:
            if t in self.idf:
                tt, _ = self._tf_tilde(d, t)
                if tt:
                    s += self.idf[t] * tt / (self.k1 + tt)
        return s

    def search(self, query: str, k: int = 10) -> List[Tuple[str, float]]:
        q = tokenize(query)
        scored = [(d, self.score(d, q)) for d in self.ids]
        scored = [x for x in scored if x[1] > 0]
        scored.sort(key=lambda x: (-x[1], x[0]))
        return scored[:k]

    def explain(self, d: str, query: str) -> Dict[str, Dict[str, float]]:
        out = {}
        for t in tokenize(query):
            if t in self.idf:
                tt, parts = self._tf_tilde(d, t)
                if tt:
                    out[t] = {"idf": round(self.idf[t], 3),
                              "contribution": round(self.idf[t] * tt / (self.k1 + tt), 3),
                              "fields": {f: round(v, 3) for f, v in parts.items()}}
        return out
