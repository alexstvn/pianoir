"""Build searchable document representations (fields) for every work.

Joins data/corpus/works.jsonl with whatever enrichment files exist:
  data/enrich/wikipedia.jsonl   -> wiki, wiki_composer
  data/enrich/mm_<name>.jsonl   -> mm_<name>
"""
from __future__ import annotations

from typing import Dict, List

from . import config
from .lexicon import gloss
from .util import read_jsonl


def _meta_raw(w: Dict) -> str:
    parts = [w.get("title"), w.get("alt_title"), w.get("opus"), w.get("key"), w.get("movements"),
             w.get("year"), w.get("era"), w.get("instrumentation"), " ".join(w.get("tags", [])),
             w.get("dedication")]
    return " ; ".join(p for p in parts if p)


def _meta_norm(w: Dict) -> str:
    raw = _meta_raw(w)
    extra = [raw, w.get("era_bucket", ""), gloss(raw + " " + w.get("era_bucket", ""))]
    key = (w.get("key") or "").lower()
    if "minor" in key:
        extra.append("minor_key minor")
    elif "major" in key:
        extra.append("major_key major")
    return " ".join(e for e in extra if e)


def load_enrichments() -> Dict[str, Dict[str, str]]:
    """{field_name: {work_id: text}}"""
    out: Dict[str, Dict[str, str]] = {}
    wiki = read_jsonl(config.ENRICH_DIR / "wikipedia.jsonl")
    if wiki:
        out["wiki"] = {r["id"]: (r.get("work") or {}).get("extract", "") for r in wiki}
        out["wiki_composer"] = {r["id"]: (r.get("composer") or {}).get("extract", "") for r in wiki}
    for p in sorted(config.ENRICH_DIR.glob("mm_*.jsonl")):
        out[p.stem] = {r["id"]: r.get("text", "") for r in read_jsonl(p)}
    return out


def build_docs(works: List[Dict] = None) -> Dict[str, Dict[str, str]]:
    works = works if works is not None else read_jsonl(config.CORPUS_JSONL)
    enrich = load_enrichments()
    docs = {}
    for w in works:
        d = {
            "title": " ".join(x for x in [w.get("title", ""), w.get("alt_title", "")] if x),
            "composer": w.get("composer", ""),
            "meta_raw": _meta_raw(w),
            "meta_norm": _meta_norm(w),
        }
        for field, by_id in enrich.items():
            d[field] = by_id.get(w["id"], "")
        docs[w["id"]] = d
    return docs


def available_fields(docs: Dict[str, Dict[str, str]]) -> set:
    return {f for d in docs.values() for f, t in d.items() if t}
