# PianoIR: finding solo piano works by musical style

CS 6200 (Information Retrieval) final project.

Pianists often look for *a kind* of piece ("something stormy", "a slow piece in a minor key", "waltzes")
rather than a specific title, but IMSLP, the largest free score library, can only be searched by title,
composer and catalogue number. PianoIR retrieves solo piano works from [IMSLP](https://imslp.org) for
short natural-language style queries, and measures how much each layer of **document processing** helps:

| Stage | Evidence added | Runs |
|---|---|---|
| **metadata** | IMSLP metadata, raw vs. normalized (keys, eras, multilingual tempo/genre glosses); IMSLP's own site search as a baseline | `bm25_meta`, `bm25_meta_norm`, `imslp_search` |
| **wikipedia** | The work's Wikipedia article (+ the composer's): *external* evidence | `bm25_wiki_only`, `bm25_meta_wiki` |
| **multimodal** | A free local vision model (Gemma 3 via Ollama) describes sampled score pages, with and without being told the title: *internal* evidence | `bm25_mm_ollama`, `bm25_mm_ollama_blind` |
| **combined** | All of the above in one ranking | `bm25_all` |

Every run uses **BM25F, written from scratch** (`pianoir/bm25.py`). The website runs the same algorithm in
JavaScript, and a test checks that both give identical rankings.

**Headline results** (Q01–Q10, 209 graded judgments, nDCG@10): raw metadata 0.418 → normalized
metadata 0.655 → + Wikipedia 0.698 → all evidence **0.726**. IMSLP's own search finds none of the
collection's works for any query. Full tables: [`data/eval/summary.md`](data/eval/summary.md).

This README has two parts:

1. **[Viewing the project](#part-1-viewing-the-project-no-installation)**: the website, where every
   deliverable is, and what each file and folder contains. Nothing to install.
2. **[Rebuilding it locally](#part-2-rebuilding-it-locally)**: how to run the code, and the steps used
   to build the collection, runs and judgments from scratch.

---

# Part 1: Viewing the project (no installation)

## 1.1 The website

**<https://alexstvn.github.io/pianoir/>** (served by GitHub Pages from the `docs/` folder)

| Page | What it shows |
|---|---|
| **Home** | The evidence stages, and a sample-query demo: pick one of the 12 queries and a run to see its ranked result cards, with grades. |
| **Explore** | A live search box running BM25F in the browser over the collection. Fields (metadata, Wikipedia, score descriptions) can be switched on and off and reweighted; each card has a "why this rank?" breakdown by term and field. |
| **Reports** | The queries and their narratives, every judged result with its grade and justification, and the metrics by run and by query type. |
| **Add a score** | A demo of the score-selection rule: searches IMSLP from the browser and picks the best PDF for a work. It doesn't change the collection. |

Each result card links to the work's IMSLP page, the chosen score PDF and its Wikipedia article.

## 1.2 Where to find each deliverable

| Deliverable | File(s) |
|---|---|
| Queries and narratives (12) | [`data/queries/queries.json`](data/queries/queries.json) |
| **All relevance judgments** (209: grade 1–3, justification, evidence used, quoted evidence) | [`data/qrels/qrels.json`](data/qrels/qrels.json); TREC format: [`data/qrels/qrels.trec`](data/qrels/qrels.trec) |
| The 51 judgments from the submitted sample, as submitted | [`data/judgments/submitted_annotations.csv`](data/judgments/submitted_annotations.csv) |
| The collection (100 documents with all metadata) | [`data/corpus/works.jsonl`](data/corpus/works.jsonl) |
| **The score PDFs** (one per document or set) | [`data/pdfs/`](data/pdfs/): sources and licenses in [`data/pdfs/README.md`](data/pdfs/README.md) |
| Wikipedia text attached to each document | [`data/enrich/wikipedia.jsonl`](data/enrich/wikipedia.jsonl) |
| The model's score descriptions (title given / blind) | [`data/enrich/mm_ollama.jsonl`](data/enrich/mm_ollama.jsonl), [`data/enrich/mm_ollama_blind.jsonl`](data/enrich/mm_ollama_blind.jsonl) |
| Manual ratings of those descriptions | [`data/judgments/mm_review.csv`](data/judgments/mm_review.csv) |
| Ranked results of every run | [`data/runs/`](data/runs/) (`<run>.json` with scores, `<run>.trec` in TREC format) |
| **Metrics** (overall, per query type, per query) | [`data/eval/summary.md`](data/eval/summary.md) (readable), [`data/eval/summary.json`](data/eval/summary.json) |
| Report tables (LaTeX, generated from the files above) | [`section2_report/`](section2_report/) |

## 1.3 Repository layout

```
README.md
requirements.txt            Python dependencies
pianoir/                    the Python package (run as: python3 -m pianoir <command>)
  __main__.py               command line: every command used in Part 2
  config.py                 paths, the runs and their BM25F field weights, k1/b, relevance scale
  imslp.py                  IMSLP API client, wikitext cleaning, score-selection rule
  gather.py                 seed list -> data/corpus/works.jsonl (incl. single pieces of sets)
  lexicon.py                multilingual tempo dictionary, expression and genre glosses
  text.py, bm25.py          tokenizer and BM25F
  fields.py                 builds each document's searchable fields
  search.py                 runs the queries -> data/runs/
  baseline.py               IMSLP site-search baseline
  wikipedia.py              Wikipedia enrichment
  pdfs.py                   PDF import, page detection, thumbnails
  multimodal.py             score-page descriptions with a local Ollama model
  judging.py                pooling, judgment import, terminal judging tool
  judge_server.py           local judging web app (judge-ui); its page is in judge_static/
  evaluate.py               P@k, nDCG@k, AP, RR, judged@k
  export_site.py            writes the website's data (docs/data/)
data/
  seed/
    works_seed.csv          the collection definition: one row per document (see 2.4)
    wikipedia_overrides.csv hand-checked Wikipedia article for a document (NONE = no article)
    score_overrides.csv     hand-picked IMSLP file for a work, overriding the selection rule
  queries/queries.json      queries, query types, narratives
  corpus/works.jsonl        the 100 searchable documents (generated by gather)
  corpus/parents.jsonl      the 14 sets whose single pieces are documents (not searched themselves)
  enrich/                   Wikipedia text and score descriptions (generated)
  runs/                     ranked results per run (generated)
  judgments/                submitted sample, judging pools, description ratings
  qrels/                    all judgments (qrels.json, qrels.trec)
  eval/                     metrics (generated)
  pdfs/                     score PDFs + manifest.csv (IMSLP link and file number for each)
docs/                       the GitHub Pages website (static HTML/CSS/JS + docs/data/*.json)
section2_report/            generates the report's results and judgment tables
tests/                      pytest tests
```

## 1.4 Queries, documents and judgments

* **Queries.** 12 short style queries, labeled by type from *objective* (checkable in the score or
  metadata: "Waltzes", "Slow pieces in minor key") to *abstract* (mood or imagery: "Water imagery",
  "Stormy, intense pieces"). Each has a narrative stating what counts as very, somewhat or not relevant.
* **Documents.** 100 documents by 37 composers: 79 whole works (one IMSLP work page each) and 21 single
  pieces from 14 sets (e.g. the "Raindrop" Prelude from Chopin's *Preludes, Op. 28*), where the judged
  piece is what a user would actually want.
* **Judgments.** Grades are 3 = very relevant, 2 = somewhat relevant, 1 = not relevant, judged against
  the narrative. Each `qrels.json` entry looks like this:

  ```json
  "Q01": {
    "ravel-jeux-deau": {
      "grade": 3,
      "justification": "Title and music depict fountain/water play",
      "description_check": "“shimmering, and cascading piano figurations, which are meant to evoke the sound of flowing water”",
      "evidence_used": "wikipedia, imslp metadata",
      "first_judged_in": "submitted_annotations"
    }
  }
  ```

  `first_judged_in` records where the pair came from: the submitted sample, or the earliest evidence
  stage whose top-12 pool contained it (`judge-ui:metadata`, `judge-ui:wikipedia`, ...).
* **Metrics.** nDCG@k with gain 2^(g−1)−1 (a 3 is worth three times a 2) is the main metric. For P@k,
  MAP and MRR, grade ≥ 2 counts as relevant. **judged@10** is the share of a run's top 10 that has a
  grade; unjudged results count as non-relevant, so runs with lower judged@10 are under-estimated.

---

# Part 2: Rebuilding it locally

## 2.1 Requirements

* Python 3.9+ and the packages in `requirements.txt` (`requests`, `pillow`, `pypdfium2`, `pytest`).
* For the multimodal stage only: [Ollama](https://ollama.com) with the `gemma3` model (free, runs
  locally; about 3 GB).
* **I had to use blind vs not blind Ollama for the two models due API key or cost restrictions for other models**

```bash
git clone https://github.com/alexstvn/pianoir.git && cd pianoir
pip3 install -r requirements.txt
```

## 2.2 Quick check (offline, a few seconds)

The repository already contains everything generated, so these work without fetching anything:

```bash
python3 -m pianoir status                          # what data exists, which runs are ready
python3 -m pianoir search --query "water imagery"  # rank the collection for any query
python3 -m pianoir evaluate                        # recompute every metric from data/runs + data/qrels
python3 -m pytest -q tests                         # 10 tests, incl. Python vs JavaScript BM25F
python3 -m http.server -d docs 8000                # the website at http://localhost:8000
```

## 2.3 Building from scratch: the steps used

Each evidence stage follows the same loop: **add evidence → search → pool → judge → evaluate**.
Pooling at a stage takes the top 12 of every run in that stage *and all earlier stages*, keeps existing
judgments, and leaves only new query–work pairs to grade, so each stage's judging builds on the last.

### Step 0: Define the collection and queries

* `data/seed/works_seed.csv` lists every document with its IMSLP page (see 2.4). Works were chosen to
  cover every work in the submitted sample and to give each query a mix of likely relevant and
  non-relevant candidates.
* `data/queries/queries.json` holds the 10 queries and narratives from the submitted sample (Q01–Q10),
  plus two objective queries added afterwards (Q11 "Classical-era pieces in a minor key", Q12 "Fast pieces in a
  major key"). `data/judgments/submitted_annotations.csv` holds the sample's 51 graded annotations
  (already merged into `qrels`).

### Step 1: Metadata

```bash
python3 -m pianoir gather                 # fetch IMSLP metadata via its API -> data/corpus/works.jsonl
python3 -m pianoir stats                  # era balance, chosen scores, non-solo flags
python3 -m pianoir search --stage metadata
python3 -m pianoir baseline               # IMSLP's own search, mapped onto the collection
python3 -m pianoir pool --stage metadata
python3 -m pianoir judge-ui               # grade the pool in the browser (easier to judge quick)
python3 -m pianoir evaluate
```

`gather` cleans IMSLP's wikitext (key and movement-list templates), rejects works not for solo piano,
builds single pieces of sets from their set's page, and picks one score PDF per work (2.4). IMSLP
responses are cached in `data/cache/` (not committed), so a fresh run makes about one request per
second.

### Step 2: Wikipedia (external evidence)

```bash
export PIANOIR_CONTACT="user@northeastern.edu"  # optional: Wikimedia throttles anonymous clients
python3 -m pianoir wikipedia              # -> data/enrich/wikipedia.jsonl
python3 -m pianoir search --stage wikipedia && python3 -m pianoir pool --stage wikipedia
python3 -m pianoir judge-ui               # grade the new pairs, then evaluate
```

Few IMSLP pages link to Wikipedia, so most articles are found by search. Matches were reviewed by hand,
and wrong ones are corrected in `data/seed/wikipedia_overrides.csv`. 88 of the 100 documents have an
article about the work; all have one about the composer.

### Step 3: Score PDFs and descriptions (internal evidence)

IMSLP PDFs need to be downloaded manually and imported (they're already in `data/pdfs/`):

```bash
python3 -m pianoir download-pdfs --open 10    # opens the next 10 IMSLP download pages in the browser
python3 -m pianoir import-pdfs ~/Downloads    # matches saved files to documents -> data/pdfs/<id>.pdf
python3 -m pianoir thumbs                     # first-page thumbnails for the website
```
`download-pdfs` will open up the next 10 PDFs left to download and `import-pdfs` will convert them into saved documents. It's important to cycle between these two commands since this is how `download-pdfs` will determine the next 10 documents to download.

Then, in judge-ui's **Pages** tab, the first and last page of the music should be set for every document, so covers and prefaces are skipped and single pieces point at their own pages. 

The local vision model describes four pages spread evenly across that range, twice:

```bash
brew install ollama && ollama pull gemma3
python3 -m pianoir describe                   # given title + composer  -> data/enrich/mm_ollama.jsonl
python3 -m pianoir describe --blind           # pages only              -> data/enrich/mm_ollama_blind.jsonl
python3 -m pianoir search --stage multimodal && python3 -m pianoir pool --stage multimodal
python3 -m pianoir judge-ui                   # grade new pairs; rate descriptions in the Descriptions tab
```

Each description is a fixed set of fields (tempo markings and character, meter, texture, harmony and
key, technical demands, difficulty, mood and imagery, style period, genre, summary) and lists the pages
it used. The blind run is the control: told the title, the model tends to describe what it already knows about a piece rather than what is printed.

### Step 4: Combined run, evaluation and outputs
Run this after manually judging everything in `judge-ui`!
```bash
python3 -m pianoir search --stage combined && python3 -m pianoir pool --stage combined
python3 -m pianoir evaluate                       # -> data/eval/summary.md and .json
python3 -m pianoir export-site                    # -> docs/data/ for the website
python3 section2_report/make_tables.py            # -> the report's LaTeX tables
```

## 2.4 How the collection is defined

Each row of `data/seed/works_seed.csv` has a `role`:

* `work`: one IMSLP work page = one document (79).
* `excerpt`: one piece of a set (21). `part_match` picks its line from the set's movement list, and it
  shares the set's PDF.
* `parent`: the set itself, fetched for its metadata and PDF but not searched (14).

`pdf_pages` (e.g. `3-24`, 1-based) marks where the music is in the PDF. Rows starting with `#` are
disabled: 12 works from an earlier draft of the collection, kept so they can be switched back on (their
PDFs aren't committed).

**Score selection (one PDF per work).** Only IMSLP's *Sheet Music* files are considered (not
arrangements). Candidates are ranked by these criteria, each breaking ties left by the one before
(`pianoir/imslp.py: score_quality, choose_best_score`):

1. **Complete score**, not a selection or single part.
2. **Printed, not handwritten**: not a manuscript scan, and no mention of manuscript, autograph,
   facsimile or similar in its description (IMSLP files many facsimiles as normal scans).
3. **Modern engraving**: newly typeset, or published in 1850 or later (plate numbers are not mistaken
   for years).
4. **Most downloads.** IMSLP's star ratings can't be used: they are filled in by JavaScript, so every
   file reads 0.0/10 outside a browser.

Each pick records why it won (`score.selection` in `works.jsonl`). A pick can be overridden in
`data/seed/score_overrides.csv`, followed by `python3 -m pianoir gather --refresh`.

## 2.5 The judging app

```bash
python3 -m pianoir judge-ui      # opens http://127.0.0.1:8765 (Ctrl+C to stop)
```

A **local** web app, kept separate from the public website because it writes to the data files:

* **Relevance**: for a chosen stage and query, shows the narrative and each pooled work with its score
  pages, IMSLP metadata and Wikipedia text. Grade 1–3, write a justification, tick the evidence used,
  and press Enter to save and move on. To avoid bias, the pool is shuffled, and which runs retrieved
  each work and the model's descriptions are hidden by default. Saves directly to `data/qrels/`.
* **Pages**: click the first and last page of the music for each document (writes `pdf_pages`).
* **Descriptions**: the pages the model saw, beside its title-given and blind descriptions, labeled
  A/B until rated. Rate each for accuracy, specificity and invented details, and pick the better one.
* **Rankings**: every run's top 10 for a query side by side, coloured by grade, with live metrics.

## 2.6 Known limitations

* **Small and single-assessor.** 100 documents and 12 queries, all judged by the author, who also wrote
  the queries. Results show trends, not statistically significant differences.
* **Lexicon bias.** The glosses in `pianoir/lexicon.py` were written by hand and some overlap with the
  queries (e.g. *barcarolle* → water), so part of the normalized-metadata gain reflects the author's
  knowledge.
* **Whole works vs. movements.** Most documents are whole works, but relevance often depends on one
  movement. Two sets also keep a piece as a separate document (*Kinderszenen* / *Träumerei*, Chopin's
  Sonata No. 2 / *Marche funèbre*), so those overlap.
* **Copyright limits the period.** "Contemporary" works on IMSLP are mostly early 20th century, because
  later works are still under copyright.
* **Score descriptions are not ground truth.** Even blind, the model can read the title printed on
  page 1, and it sometimes invents markings or cannot read time signatures properly.
