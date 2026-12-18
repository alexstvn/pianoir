"""Build data/corpus/works.jsonl from data/seed/works_seed.csv.

Seed columns:
  id          stable slug used everywhere (filenames, qrels, site); a leading "#" disables the row
  role        work    (default) one IMSLP page = one searchable document
              parent  an IMSLP set that is fetched but NOT searched; its pieces are documents
              excerpt one piece of a set (e.g. Op.28 No.15), built from its parent's record
  part_of     excerpt only: id of the parent row (a parent or a work)
  composer    "Frédéric Chopin"
  query       free text used to find the IMSLP page if imslp_page is blank
  imslp_page  exact IMSLP page title (filled in automatically after a
              successful lookup -- pin it by hand if the lookup picks wrong)
  era_bucket  Baroque | Classical | Romantic | Late Romantic/Impressionist | 20th Century
  title, key  excerpt only: the piece's own title (with nickname) and key
  part_match  excerpt only: regex picking the piece's line(s) from the parent's movement list
  pdf_pages   where the music is in the PDF, e.g. "3-24" (1-based PDF pages, inclusive).
              Excerpts: the piece's pages in the set's PDF (required before `describe`).
              Works: optional; skips covers, prefaces and editor notes. Used by the score viewer
              and to choose which pages the multimodal model sees.
  notes       anything (ignored by code)

Works and excerpts -> data/corpus/works.jsonl (the collection); parents -> parents.jsonl.
"""
from __future__ import annotations

import csv
import re
from typing import Dict, List

from . import config
from .imslp import IMSLP, resolve_page
from .util import log, read_jsonl, write_jsonl

SEED_FIELDS = ["id", "role", "part_of", "composer", "query", "imslp_page", "era_bucket",
               "title", "key", "part_match", "pdf_pages", "notes"]


def read_seed(include_disabled: bool = False) -> List[Dict[str, str]]:
    with config.SEED_CSV.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("id")]
    for r in rows:
        r["role"] = (r.get("role") or "work").strip()
    return rows if include_disabled else [r for r in rows if not r["id"].startswith("#")]


def write_seed(rows: List[Dict[str, str]]) -> None:
    with config.SEED_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SEED_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def read_score_overrides() -> Dict[str, int]:
    """work id -> IMSLP file index to use instead of the automatic pick."""
    if not config.SCORE_OVERRIDES_CSV.exists():
        return {}
    with config.SCORE_OVERRIDES_CSV.open(encoding="utf-8", newline="") as f:
        return {r["id"]: int(r["file_index"]) for r in csv.DictReader(f)
                if r.get("id") and (r.get("file_index") or "").strip().isdigit()}


def _movement_lines(movements: str) -> List[str]:
    return [x.strip() for x in re.split(r"\s*[;#*]\s*|\s:|:\s", movements or "") if x.strip()]


def build_excerpt(row: Dict[str, str], parent: Dict) -> Dict:
    """A single piece of a set: inherits the parent's IMSLP metadata and score file."""
    rec = {k: v for k, v in parent.items() if k not in ("alt_scores", "role")}
    lines = _movement_lines(parent.get("movements", ""))
    if lines and re.match(r"^\d+ [^\d]+$", lines[0]):  # "4 mazurkas" header
        lines = lines[1:]
    sel = (row.get("part_match") or "").strip()
    if re.fullmatch(r"#\d+", sel):  # unnumbered lists: "#4" = the 4th item
        n = int(sel[1:])
        picked = lines[n - 1:n]
    else:
        pat = re.compile(sel or r"(?!x)x", re.I)
        picked = [l for l in lines if pat.search(l)]
    rec.update({
        "id": row["id"], "role": "excerpt", "part_of": parent["id"], "part_of_title": parent["title"],
        "title": row.get("title") or parent["title"], "alt_title": "", "key": row.get("key", ""),
        "movements": " ; ".join(picked),
        "duration": "",               # the parent's duration is for the whole set
        "wikipedia_links": [],        # the set's link would be wrong: use wikipedia_overrides.csv
        "era_bucket": row.get("era_bucket") or parent.get("era_bucket", ""),
        "pdf_id": parent.get("pdf_id") or parent["id"], "pdf_pages": row.get("pdf_pages", ""),
    })
    return rec


def gather(only: List[str] = None, refresh: bool = False) -> None:
    client = IMSLP()
    pins = read_score_overrides()
    all_rows = read_seed(include_disabled=True)
    seed = [r for r in all_rows if not r["id"].startswith("#")]
    existing = {r["id"]: r for r in read_jsonl(config.CORPUS_JSONL) + read_jsonl(config.PARENTS_JSONL)}
    failures = []
    fetch_rows = [r for r in seed if r["role"] != "excerpt"]
    for i, row in enumerate(fetch_rows, 1):
        wid = row["id"]
        if only and wid not in only:
            continue
        if wid in existing and not refresh and not only:
            continue
        try:
            page = row.get("imslp_page") or resolve_page(client, row["query"], row["composer"])
            if not page:
                raise LookupError("no IMSLP search hit naming %s" % row["composer"])
            rec = client.fetch_work(page, pin=pins.get(wid))
            if wid in pins and (rec["score"] or {}).get("file_index") != pins[wid]:
                log("  [!] pinned file #%d not found among %s's score files" % (pins[wid], wid))
            rec["id"] = wid
            rec["role"] = row["role"]
            rec["era_bucket"] = row.get("era_bucket", "")
            row["imslp_page"] = rec["imslp_page"]
            existing[wid] = rec
            sc = rec["score"] or {}
            flag = "" if rec["is_solo_piano"] else "  [!] not tagged solo piano"
            log("[%2d/%d] %-30s -> #%s %s%s" % (
                i, len(fetch_rows), wid, sc.get("file_index", "-"), sc.get("selection", ""), flag))
        except Exception as e:  # keep crawling; report at the end
            failures.append((wid, str(e)))
            log("[%2d/%d] %-34s !! %s" % (i, len(fetch_rows), wid, e))
    for row in seed:  # pdf_pages lives in the seed CSV for every row; keep the corpus in step with it
        if row["role"] != "excerpt" and row["id"] in existing:
            existing[row["id"]]["pdf_pages"] = (row.get("pdf_pages") or "").strip()
    for row in seed:  # excerpts are rebuilt from their parent every time (cheap, no network)
        if row["role"] != "excerpt":
            continue
        parent = existing.get(row.get("part_of", ""))
        if not parent:
            failures.append((row["id"], "part_of %r is not a gathered row" % row.get("part_of")))
            continue
        existing[row["id"]] = build_excerpt(row, parent)
        if not existing[row["id"]]["movements"] and row.get("part_match"):
            log("  [!] %s: part_match %r found nothing in %s's movement list" % (row["id"], row["part_match"], parent["id"]))
    docs = [existing[r["id"]] for r in seed if r["role"] != "parent" and r["id"] in existing]
    parents = [existing[r["id"]] for r in seed if r["role"] == "parent" and r["id"] in existing]
    write_jsonl(config.CORPUS_JSONL, docs)
    write_jsonl(config.PARENTS_JSONL, parents)
    write_seed(all_rows)  # persist resolved page titles so reruns are deterministic (keeps "#" rows)
    n_ex = sum(1 for d in docs if d.get("role") == "excerpt")
    log("\nWrote %d documents (%d works + %d excerpts) to %s; %d parent sets to %s"
        % (len(docs), len(docs) - n_ex, n_ex, config.CORPUS_JSONL, len(parents), config.PARENTS_JSONL.name))
    if failures:
        log("Failures (%d) -- fix the 'query' or pin 'imslp_page' in the seed CSV:" % len(failures))
        for wid, err in failures:
            log("  %s: %s" % (wid, err))


def corpus_stats() -> None:
    works = read_jsonl(config.CORPUS_JSONL)
    from collections import Counter
    log("documents: %d (%d excerpts of sets)" % (len(works), sum(1 for w in works if w.get("role") == "excerpt")))
    log("by era_bucket: %s" % dict(Counter(w.get("era_bucket") for w in works)))
    log("by IMSLP Piece Style: %s" % dict(Counter(w.get("era") for w in works)))
    log("with Wikipedia link on IMSLP: %d" % sum(1 for w in works if w.get("wikipedia_links")))
    log("not tagged solo piano: %s" % [w["id"] for w in works if not w.get("is_solo_piano")])
    log("no score chosen: %s" % [w["id"] for w in works if not w.get("score")])
    q = [((w.get("score") or {}).get("quality") or {}) for w in works]
    log("chosen scores: %d printed / %d manuscript-like; %d typeset, %d modern print, %d year unknown, %d older print" % (
        sum(1 for x in q if x.get("printed")), sum(1 for x in q if x and not x.get("printed")),
        sum(1 for x in q if x.get("typeset")), sum(1 for x in q if x.get("modern") == 2 and not x.get("typeset")),
        sum(1 for x in q if x.get("modern") == 1), sum(1 for x in q if x.get("modern") == 0)))
