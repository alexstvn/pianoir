"""IMSLP client + parsers.

IMSLP is a MediaWiki site, so we use the standard api.php:
  * action=query&list=search  -> find a work page from a free-text query
  * action=parse&prop=wikitext -> structured "WORK INFO" fields + file metadata
  * action=parse&prop=text     -> rendered HTML, which is the only place that
                                  exposes download counts and ratings

Score selection rule ("most used / best reviewed, no transcriptions"):
  1. only files under the *Sheet Music* section, before "Arrangements and
     Transcriptions"  -> excludes transcriptions/arrangements
  2. prefer files whose description says "Complete Score"
  3. prefer printed editions over manuscript scans
  4. rank by total downloads, then rating
"""
from __future__ import annotations

import html as htmllib
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote

from . import config
from .util import PoliteSession, fold_accents

KEY_NAMES = {"c": "C", "d": "D", "e": "E", "f": "F", "g": "G", "a": "A", "b": "B"}


# =================================================================== API calls
class IMSLP:
    def __init__(self, session: Optional[PoliteSession] = None):
        self.http = session or PoliteSession()

    def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        data = self.http.get_json(config.IMSLP_API, {
            "action": "query", "list": "search", "srsearch": query,
            "srnamespace": 0, "srlimit": limit, "format": "json",
        })
        return data.get("query", {}).get("search", [])

    def parse(self, page: str, prop: str) -> Tuple[str, str]:
        """Return (resolved_title, content) for prop in {'wikitext','text'}."""
        data = self.http.get_json(config.IMSLP_API, {
            "action": "parse", "page": page, "prop": prop,
            "redirects": 1, "format": "json",
        })
        if "error" in data:
            raise LookupError("IMSLP: %s (%s)" % (data["error"].get("info"), page))
        p = data["parse"]
        return p["title"], p[prop]["*"]

    def fetch_work(self, page: str, pin: Optional[int] = None) -> Dict[str, Any]:
        title, wikitext = self.parse(page, "wikitext")
        _, html = self.parse(title, "text")
        return build_record(title, wikitext, html, pin=pin)


def resolve_page(client: IMSLP, query: str, composer: str) -> Optional[str]:
    """Pick the first search hit whose page title names the composer."""
    surname = fold_accents(composer.split()[-1]).lower()
    # IMSLP search is strict: retry without catalogue numbers if nothing matches
    simpler = re.sub(r"\b(Op|BWV|K|D|L|M|S|Sz|Hob|HWV|CD|WoO|RCT|JB)\.?\s*[\w.:/-]*\d[\w.:/-]*", "", query)
    for q in dict.fromkeys([query, simpler.strip()]):
        for hit in client.search(q):
            t = hit["title"]
            if t.startswith(("Category:", "List of")):
                continue
            m = re.search(r"\(([^()]+)\)\s*$", t)  # composer is the trailing "(Surname, First)"
            if m and surname in fold_accents(m.group(1)).lower():
                return t
    return None


# =================================================================== wikitext
def clean_wikitext(s: str) -> str:
    """Turn IMSLP wikitext values into plain text."""
    if not s:
        return ""
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"\{\{(?:Key|K)\|([^}|]+)\}\}", lambda m: key_name(m.group(1)), s)
    # movement lists: {{#subitem:id=..|level=1|number=4|title=Largo (E minor)}} -> "; 4. Largo (E minor)"
    s = re.sub(r"\{\{#subitem:([^{}]*)\}\}", _subitem, s)
    # {{LinkEd|First|Last|1830|1916}} / LinkArr / LinkTr / LinkComp -> "First Last"
    s = re.sub(r"\{\{Link\w*\|([^|}]*)\|([^|}]*)[^}]*\}\}", r"\1 \2", s)
    s = re.sub(r"\{\{wp\|[^|}]*:([^|}]+)[^}]*\}\}", r"Wikipedia: \1", s)
    for _ in range(3):  # strip remaining (possibly nested) templates
        s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]+)\]", r"\1", s)
    s = re.sub(r"<br\s*/?>", "; ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("'''", "").replace("''", "")
    s = htmllib.unescape(s)
    s = re.sub(r"\s+", " ", s)
    return re.sub(r":\s*;\s*", ": ", s).strip(" ;")


def _subitem(m) -> str:
    params = dict(p.split("=", 1) for p in m.group(1).split("|") if "=" in p)
    num, title = params.get("number", "").strip(), params.get("title", "").strip()
    return "; %s%s" % (num + ". " if num else "", title) if title else ""


def key_name(code: str) -> str:
    """IMSLP {{Key|g}} -> 'G minor', {{Key|Eb}} -> 'E-flat major', {{Key|f#}} -> 'F-sharp minor'."""
    code = code.strip()
    if not code or code[0].lower() not in KEY_NAMES:
        return code
    letter = code[0]
    rest = code[1:].lower().replace("-", "")
    acc = ""
    if rest.startswith(("b", "flat", "es")):
        acc = "-flat"
    elif rest.startswith(("#", "s", "sharp", "is")):
        acc = "-sharp"
    mode = "minor" if letter.islower() else "major"
    return "%s%s %s" % (KEY_NAMES[letter.lower()], acc, mode)


def parse_work_info(wikitext: str) -> Dict[str, str]:
    i = wikitext.find("*****WORK INFO*****")
    if i < 0:
        return {}
    j = wikitext.find("*****COMMENTS*****", i)
    block = wikitext[i: j if j > 0 else None]
    out = {}
    for m in re.finditer(r"^\|([^=\n|]+)=(.*?)(?=^\||\Z)", block, re.M | re.S):
        out[m.group(1).strip()] = m.group(2).strip()
    return out


def parse_file_image_types(wikitext: str) -> Dict[str, str]:
    """Map PDF filename -> Image Type ('Normal Scan', 'Manuscript Scan', 'Typeset', ...)."""
    out = {}
    for blk in re.findall(r"\{\{#fte:imslpfile(.*?)\n\}\}", wikitext, re.S):
        itype = re.search(r"\|Image Type=([^\n|]*)", blk)
        for fn in re.findall(r"\|File Name \d+=([^\n|]+)", blk):
            out[_norm_fn(fn)] = itype.group(1).strip() if itype else ""
    return out


def wikipedia_links(raw_external_links: str) -> List[Dict[str, str]]:
    return [{"lang": m.group(1), "title": m.group(2).strip()}
            for m in re.finditer(r"\{\{wp\|(\w+):([^|}]+)", raw_external_links or "")]


def _norm_fn(fn: str) -> str:
    return fold_accents(unquote(htmllib.unescape(fn))).replace(" ", "_").strip().lower()


# =================================================================== HTML files
def _section(html: str, start_ids: List[str], end_ids: List[str]) -> str:
    heads = [(m.start(), m.group(1)) for m in re.finditer(r'<span class="mw-headline" id="([^"]+)"', html)]
    start = next((pos for pos, hid in heads if hid in start_ids), None)
    if start is None:
        return ""
    end = next((pos for pos, hid in heads if pos > start and hid in end_ids), len(html))
    return html[start:end]


def _abs(u: str) -> str:
    if not u:
        return ""
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("/"):
        return "https://imslp.org" + u
    return u


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse_score_files(html: str, image_types: Dict[str, str]) -> List[Dict[str, Any]]:
    """Every PDF in the Sheet Music section, excluding arrangements/transcriptions."""
    sheet = _section(html, ["Sheet_Music", "Scores"],
                     ["Arrangements_and_Transcriptions", "Arrangements", "General_Information",
                      "Navigation_etc."])
    files: List[Dict[str, Any]] = []
    for edition in re.split(r'<div class="we">', sheet)[1:]:
        info = {}
        for th, td in re.findall(r"<th>(.*?)</th>\s*<td>(.*?)</td>", edition, re.S):
            info[re.sub(r"\s+", "", _text(th))] = _text(td)
        thumb = re.search(r'<div class="we_thumb">.*?<img[^>]+src="([^"]+)"', edition, re.S)
        for m in re.finditer(r'<div id="IMSLP(\d+)" class="we_file.*?(?=<div id="IMSLP\d+"|<table class="we_edition_info|\Z)',
                             edition, re.S):
            blk, idx = m.group(0), int(m.group(1))
            desc = re.search(r'<span title="Download this file">(.*?)</span></a>', blk, re.S)
            pdf = re.search(r'<span class="hidden"><a href="(/images/[^"]+)"', blk)
            prev = re.search(r'\(<a href="(/images/[^"]+)"[^>]*>Preview</a>\)', blk)
            size = re.search(r"#\d+</a>\s*-\s*([\d.]+)(MB|KB),\s*(\d+)\s*pp", blk)
            dls = re.search(r'Total number of downloads:\s*(\d+)', blk)
            rating = re.search(r"current-rating-\d+'[^>]*>([\d.]+)/10", blk)
            nrat = re.search(r"num-of-ratings-\d+'>([^<]*)<", blk)
            pdf_path = pdf.group(1) if pdf else ""
            fn = _norm_fn(pdf_path.rsplit("/", 1)[-1]) if pdf_path else ""
            n_ratings = nrat.group(1).strip() if nrat else ""
            files.append({
                "file_index": idx,
                "description": _text(desc.group(1)) if desc else "",
                "pages": int(size.group(3)) if size else None,
                "size_mb": (float(size.group(1)) / (1 if size.group(2) == "MB" else 1024)) if size else None,
                "downloads": int(dls.group(1)) if dls else 0,
                "rating": float(rating.group(1)) if rating else None,
                "num_ratings": int(n_ratings) if n_ratings.isdigit() else 0,
                "image_type": image_types.get(fn, ""),
                "editor": info.get("Editor", ""),
                "publisher": info.get("Publisher.Info.", ""),
                "misc_notes": info.get("Misc.Notes", "")[:300],
                "pdf_url": _abs(pdf_path),
                "preview_url": _abs(prev.group(1)) if prev else "",
                "thumb_url": _abs(thumb.group(1)) if thumb else "",
                "download_page": "https://imslp.org/wiki/Special:ImagefromIndex/%d" % idx,
            })
    return files


MANUSCRIPT_WORDS = re.compile(
    r"manuscript|autograph|holograph|facsimile|stichvorlage|copyist|\bin ms\b|\bmss?\b", re.I)
YEAR = re.compile(r"\b(1[5-9]\d\d|20[0-2]\d)\b")


def score_quality(f: Dict[str, Any]) -> Dict[str, Any]:
    """How readable a file is likely to be for a vision model / human, from IMSLP metadata only.

    printed : not a manuscript, by IMSLP's Image Type *and* by keywords in the description,
              publisher info, misc. notes and file name (IMSLP often files a facsimile of a
              first edition with a manuscript as a "Normal Scan")
    modern  : 2 = typeset (newly engraved, cleanest) or printed in/after SCORE_MODERN_YEAR
              1 = year unknown;  0 = older engraving (harder to read, archaic clefs/fonts)
    """
    itype = (f.get("image_type") or "").lower()
    text = " ".join([f.get("description", ""), f.get("publisher", ""), f.get("misc_notes", ""),
                     unquote(f.get("pdf_url", "").rsplit("/", 1)[-1])])
    manuscript = "manuscript" in itype or bool(MANUSCRIPT_WORDS.search(text))
    typeset = itype.startswith("typeset") or itype.startswith("tyepset")
    # plate numbers ("Plate 1578") look like years -- drop them before looking for a date
    pub = re.sub(r"\bPlates?\b[^;]*", "", f.get("publisher", ""))
    years = [int(y) for y in YEAR.findall(pub)]
    year = years[0] if years else None
    modern = 2 if typeset or (year and year >= config.SCORE_MODERN_YEAR) else (1 if year is None else 0)
    complete = bool(re.search(r"complete score", f.get("description", ""), re.I)) and not re.search(
        r"\bpart\b|selections?|\bnos?\.\s*\d", f.get("description", ""), re.I)
    return {"complete": complete, "printed": not manuscript, "modern": modern,
            "typeset": typeset, "year": year}


def choose_best_score(files: List[Dict[str, Any]], pin: Optional[int] = None
                      ) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """Rank candidate files; returns (best, next three).

    Order of preference (each step only breaks ties left by the one before):
      1. complete score of the whole work
      2. printed edition, not a manuscript / autograph / facsimile
      3. modern engraving: typeset, or published >= SCORE_MODERN_YEAR (config)
      4. most downloads -- the only popularity signal IMSLP's API exposes; ratings are
         filled in by JavaScript in the browser, so every parsed rating reads 0.0
    `pin` (an IMSLP file index from data/seed/score_overrides.csv) overrides all of this.
    """
    for f in files:
        f["quality"] = score_quality(f)

    def key(f):
        q = f["quality"]
        return (q["complete"], q["printed"], q["modern"] if config.PREFER_MODERN_EDITIONS else 0,
                f["downloads"])

    ranked = sorted(files, key=key, reverse=True)
    if pin is not None:
        pinned = [f for f in ranked if f["file_index"] == pin]
        if pinned:
            ranked = pinned + [f for f in ranked if f["file_index"] != pin]
    for f in ranked:
        q = f["quality"]
        f["selection"] = "pinned by hand" if pin is not None and f["file_index"] == pin else ", ".join(
            [("complete" if q["complete"] else "partial"), ("printed" if q["printed"] else "manuscript"),
             {2: "typeset" if q["typeset"] else "modern print (%s)" % q["year"],
              1: "year unknown", 0: "older print (%s)" % q["year"]}[q["modern"]],
             "%d downloads" % f["downloads"]])
    return (ranked[0] if ranked else None), ranked[1:4]


# =================================================================== record
def composer_from_title(title: str) -> str:
    m = re.search(r"\(([^()]+)\)\s*$", title)
    if not m:
        return ""
    parts = [p.strip() for p in m.group(1).split(",")]
    return " ".join(reversed(parts)) if len(parts) == 2 else m.group(1)


def build_record(page_title: str, wikitext: str, html: str, pin: Optional[int] = None) -> Dict[str, Any]:
    wi = parse_work_info(wikitext)
    files = parse_score_files(html, parse_file_image_types(wikitext))
    best, alts = choose_best_score(files, pin=pin)
    instr = clean_wikitext(wi.get("Instrumentation", ""))
    tags = [t.strip() for t in clean_wikitext(wi.get("Tags", "")).split(";") if t.strip()]
    # Baroque keyboard works (harpsichord/clavichord/"keyboard") are standard piano repertoire.
    instr_core = re.sub(r"\(.*?\)", "", instr) + " " + " ".join(tags)  # ignore "(for the orchestration see ...)"
    kbd = r"piano|keyboard|harpsichord|clavichord|clavier|\bpf\b|\bhpd\b|\bkbd\b"
    other = r"4 hands|four hands|2 pianos|two pianos|orchestra|violin|voice|for 2 players"
    solo = bool(re.search(kbd, instr_core, re.I)) and not re.search(other, instr_core, re.I)
    # "Version A: piano / Version B: orchestra" -- the composer's own solo version counts
    versions = re.split(r"<br\s*/?>", wi.get("Instrumentation", ""))
    if len(versions) > 1 and any(re.search(kbd, clean_wikitext(v), re.I) and not re.search(other, clean_wikitext(v), re.I)
                                 for v in versions):
        solo = True
    return {
        "imslp_page": page_title,
        "imslp_url": config.IMSLP_WIKI + page_title.replace(" ", "_"),
        "title": clean_wikitext(wi.get("Work Title", "")) or page_title.split(" (")[0],
        "alt_title": clean_wikitext(wi.get("Alternative Title", "")),
        "composer": composer_from_title(page_title),
        "opus": clean_wikitext(wi.get("Opus/Catalogue Number", "")),
        "key": clean_wikitext(wi.get("Key", "")),
        "movements": clean_wikitext(wi.get("Movements/Sections", "") or wi.get("Number of Movements/Sections", "")),
        "year": clean_wikitext(wi.get("Year/Date of Composition", "")),
        "first_pub": clean_wikitext(wi.get("Year of First Publication", "") or wi.get("First Publication", "")),
        "dedication": clean_wikitext(wi.get("Dedication", "")),
        "duration": clean_wikitext(wi.get("Average Duration", "")),
        "era": clean_wikitext(wi.get("Piece Style", "")),
        "instrumentation": instr,
        "tags": tags,
        "is_solo_piano": bool(solo),
        "wikipedia_links": wikipedia_links(wi.get("External Links", "")),
        "n_score_files": len(files),
        "score": best,
        "alt_scores": alts,
    }
