"""Central configuration: paths, polite-crawling settings, and the retrieval runs.

Each evidence *stage* (metadata -> wikipedia -> multimodal -> combined) maps
to a set of *runs* (document representations searched with BM25F). Add a run here and every other command
(search, pool, evaluate, export-site) picks it up.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SEED_CSV = DATA / "seed" / "works_seed.csv"
QUERIES_JSON = DATA / "queries" / "queries.json"
CORPUS_JSONL = DATA / "corpus" / "works.jsonl"      # the collection: works + excerpts
PARENTS_JSONL = DATA / "corpus" / "parents.jsonl"   # sets whose pieces are excerpts (not searched)
ENRICH_DIR = DATA / "enrich"
RUNS_DIR = DATA / "runs"
JUDGMENTS_DIR = DATA / "judgments"
QRELS_JSON = DATA / "qrels" / "qrels.json"
EVAL_DIR = DATA / "eval"
PDF_DIR = DATA / "pdfs"
CACHE_DIR = DATA / "cache"
SITE_DIR = ROOT / "docs"
SITE_DATA = SITE_DIR / "data"
THUMBS_DIR = SITE_DIR / "thumbs"

# ---------------------------------------------------------------- crawling
import os
# Wikimedia asks bots to identify themselves with contact info, and throttles
# anonymous-looking clients hard. Set PIANOIR_CONTACT (an email or repo URL) to
# be a good citizen and get faster Wikipedia responses.
_CONTACT = os.environ.get("PIANOIR_CONTACT", "")
USER_AGENT = "PianoIR-CourseProject/0.1 (CS6200 educational research%s) python-requests" % (
    "; " + _CONTACT if _CONTACT else "")
IMSLP_API = "https://imslp.org/api.php"
IMSLP_WIKI = "https://imslp.org/wiki/"
WIKIPEDIA_API = "https://{lang}.wikipedia.org/w/api.php"
REQUEST_DELAY_SEC = 1.0  # be polite: at most ~1 request/second per host

# ---------------------------------------------------------------- score selection
# Which PDF to use per work (see imslp.choose_best_score). Editions printed from
# this year on (or newly typeset ones) are preferred over older engravings, even
# if the older one has more downloads. Set PREFER_MODERN_EDITIONS = False to rank
# printed editions by downloads only. Pin a specific file per work in
# data/seed/score_overrides.csv.
PREFER_MODERN_EDITIONS = True
SCORE_MODERN_YEAR = 1850
SCORE_OVERRIDES_CSV = DATA / "seed" / "score_overrides.csv"

# ---------------------------------------------------------------- relevance
# Graded scale from the proposal: 1 (not relevant) .. 5 (perfect match).
GRADE_MIN, GRADE_MAX = 1, 3   # 3 = very relevant, 2 = somewhat relevant, 1 = not relevant
RELEVANT_THRESHOLD = 2  # grade >= 2 ("somewhat relevant") counts as relevant for P@k, AP, RR
POOL_DEPTH = 12         # top-k from each run goes into the judging pool (was 10 before Q11-Q12 were added)
EVAL_CUTOFFS = (5, 10)

# ---------------------------------------------------------------- BM25F
BM25_K1 = 1.2
BM25_B = 0.75

# Each run = {field_name: weight}. Field names are produced by fields.py.
#   meta_raw   : IMSLP metadata, tokenized as-is
#   title/composer : boosted copies of key metadata
#   meta_norm  : normalized metadata + glosses (era, key, genre, tempo words)
#   wiki       : Wikipedia article text for the work
#   wiki_composer : Wikipedia lead for the composer (weaker fallback evidence)
#   mm_<model> : multimodal style description of the score pages
META = {"title": 3.0, "composer": 2.0, "meta_norm": 1.0}
WIKI = {"wiki": 1.0, "wiki_composer": 0.3}

RUNS = {
    # ---- metadata only
    "bm25_meta": {
        "stage": "metadata",
        "label": "BM25 - IMSLP metadata (raw)",
        "fields": {"title": 3.0, "composer": 2.0, "meta_raw": 1.0},
    },
    "bm25_meta_norm": {
        "stage": "metadata",
        "label": "BM25 - normalized metadata + glosses",
        "fields": dict(META),
    },
    # ---- external evidence: Wikipedia
    "bm25_wiki_only": {
        "stage": "wikipedia",
        "label": "BM25 - Wikipedia text only",
        "fields": {"wiki": 1.0},
    },
    "bm25_meta_wiki": {
        "stage": "wikipedia",
        "label": "BM25 - metadata + Wikipedia",
        "fields": dict(META, **WIKI),
    },
    # ---- internal evidence: multimodal descriptions of the score
    # (local Ollama model -- free, no API key; see multimodal.py)
    "bm25_mm_ollama": {
        "stage": "multimodal",
        "label": "BM25 - metadata + local VLM score description",
        "fields": dict(META, mm_ollama=1.0),
    },
    "bm25_mm_ollama_blind": {
        "stage": "multimodal",
        "label": "BM25 - metadata + local VLM description (blind: no title given)",
        "fields": dict(META, mm_ollama_blind=1.0),
    },
    # ---- everything together
    "bm25_all": {
        "stage": "combined",
        "label": "BM25 - all evidence",
        "fields": dict(META, mm_ollama=1.0, **WIKI),
    },
}

STAGES = ["metadata", "wikipedia", "multimodal", "combined"]

# External baseline: IMSLP's own search (MediaWiki full-text).
BASELINE_RUNS = {
    "imslp_search": {"stage": "metadata", "label": "Baseline - IMSLP site search"},
}
