"""External textual evidence from Wikipedia.

For each work:
  1. Use the Wikipedia link IMSLP itself lists under "External Links" (match="imslp_link").
  2. Otherwise search Wikipedia for "<title> <composer surname>" and accept the
     top hit only if it passes a sanity check (match="search").
  0. data/seed/wikipedia_overrides.csv wins over everything (match="manual";
     title NONE rejects a wrong match)
  3. Otherwise record match="none"  -> these are reported (contract: "record
     pages with no Wiki article").
The composer's article lead is stored separately as weaker, composer-level
evidence (field `wiki_composer`).

Output: data/enrich/wikipedia.jsonl
  {id, work: {title, url, extract, match}, composer: {title, url, extract}}
"""
from __future__ import annotations

import re
from typing import Dict, Optional

from . import config
from .text import tokenize
from .util import PoliteSession, fold_accents, log, read_jsonl, write_jsonl


class Wikipedia:
    def __init__(self, lang: str = "en"):
        self.lang = lang
        self.api = config.WIKIPEDIA_API.format(lang=lang)
        self.http = PoliteSession(delay=1.0)

    def extract(self, title: str, intro_only: bool = False) -> Optional[Dict[str, str]]:
        params = {"action": "query", "prop": "extracts|info", "explaintext": 1, "redirects": 1,
                  "inprop": "url", "titles": title, "format": "json", "formatversion": 2}
        if intro_only:
            params["exintro"] = 1
        pages = self.http.get_json(self.api, params).get("query", {}).get("pages", [])
        if not pages or pages[0].get("missing"):
            return None
        p = pages[0]
        text = p.get("extract", "")
        # drop trailing boilerplate sections
        text = re.split(r"\n==+\s*(References|External links|See also|Notes|Further reading)\s*==+", text)[0]
        return {"title": p["title"], "url": p.get("fullurl", ""), "extract": text.strip()}

    def search(self, q: str, limit: int = 5):
        data = self.http.get_json(self.api, {"action": "query", "list": "search", "srsearch": q,
                                             "srlimit": limit, "format": "json", "formatversion": 2})
        return data.get("query", {}).get("search", [])


GENERIC = set("""suite suites sonata sonatas no op keyboard major minor set book livre volume vol
piece pieces piano for and the de la le les des di in on of flat sharp series serie 1re 2e""".split())


def _numbers(s: str) -> set:
    return set(re.findall(r"\d{2,}", s))


def _plausible(candidate_title: str, work: Dict, extract: str) -> bool:
    """Heuristic: share a distinctive title word, and no conflicting catalogue number."""
    if candidate_title.startswith("List of"):
        return False
    surname = fold_accents(work["composer"].split()[-1]).lower()
    cand = fold_accents(candidate_title).lower()
    if surname not in cand and surname not in fold_accents(extract[:600]).lower():
        return False
    work_title = "%s %s" % (work["title"], work.get("alt_title", ""))
    distinctive = {t for t in tokenize(work_title) if t not in GENERIC and not t.isdigit() and len(t) > 1}
    overlap = distinctive & set(tokenize(candidate_title))
    work_nums = _numbers(work.get("opus", "") + " " + work_title)
    cand_nums = _numbers(candidate_title)
    if cand_nums and work_nums and not (cand_nums & work_nums):
        return False  # e.g. "HWV 437" is not "HWV 430"
    return bool(overlap) or bool(cand_nums & work_nums)


OVERRIDES_CSV = config.DATA / "seed" / "wikipedia_overrides.csv"


def load_overrides() -> Dict[str, str]:
    """id -> exact Wikipedia title, or "NONE" to reject any match (match="manual")."""
    import csv
    if not OVERRIDES_CSV.exists():
        return {}
    with OVERRIDES_CSV.open(encoding="utf-8", newline="") as f:
        return {r["id"]: r["wikipedia_title"].strip() for r in csv.DictReader(f) if r.get("id")}


def enrich_wikipedia(lang: str = "en", refresh: bool = False) -> None:
    wp = Wikipedia(lang)
    overrides = load_overrides()
    works = read_jsonl(config.CORPUS_JSONL)
    out_path = config.ENRICH_DIR / "wikipedia.jsonl"
    old = {r["id"]: r for r in read_jsonl(out_path)} if not refresh else {}
    composer_cache: Dict[str, Optional[Dict]] = {}
    rows, counts = [], {"imslp_link": 0, "search": 0, "manual": 0, "none": 0}
    for w in works:
        if w["id"] in old and w["id"] not in overrides:
            rows.append(old[w["id"]])
            counts[old[w["id"]]["work"]["match"]] += 1
            continue
        art, match = None, "none"
        if w["id"] in overrides:
            title = overrides[w["id"]]
            if title.upper() != "NONE":
                art = wp.extract(title)
                if not art:
                    log("  !! override title not found on Wikipedia: %s" % title)
            match = "manual" if art else "none"
        for link in ([] if w["id"] in overrides else w.get("wikipedia_links", [])):
            if link["lang"] == lang:
                art = wp.extract(link["title"])
                if art:
                    match = "imslp_link"
                    break
        if not art and w["id"] not in overrides:
            surname = w["composer"].split()[-1]
            queries = ["%s %s" % (w["title"], surname)]
            if w.get("alt_title"):
                queries.append("%s %s" % (w["alt_title"].split(";")[0], surname))
            for q in queries:
                for hit in wp.search(q, limit=3):
                    cand = wp.extract(hit["title"])
                    if cand and _plausible(hit["title"], w, cand["extract"]):
                        art, match = cand, "search"
                        break
                if art:
                    break
        if w["composer"] not in composer_cache:
            composer_cache[w["composer"]] = wp.extract(w["composer"], intro_only=True)
        comp = composer_cache[w["composer"]]
        work_entry = dict(art or {"title": "", "url": "", "extract": ""}, match=match)
        rows.append({"id": w["id"], "work": work_entry, "composer": comp or {}})
        counts[match] += 1
        log("  %-32s %-10s %s" % (w["id"], match, work_entry["title"]))
    write_jsonl(out_path, rows)
    log("\nWikipedia coverage: %s -> %s" % (counts, out_path))
    missing = [r["id"] for r in rows if r["work"]["match"] == "none"]
    if missing:
        log("No article found for: %s" % ", ".join(missing))
    log("Review 'search' matches by hand -- they are heuristic.")
