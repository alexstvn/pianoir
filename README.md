# PianoIR: finding solo piano works by musical style

CS 6200 final project. Retrieve solo piano works from [IMSLP](https://imslp.org) for natural-language
style queries ("water imagery", "folk-inspired, virtuosic pieces", "funeral-sounding, short works"),
and measure how much each layer of **document processing** helps compared with raw IMSLP metadata.
Evidence is added in stages, and each stage reuses the same queries and judgments:

| Stage | Evidence added | Runs (see `pianoir/config.py`) |
|---|---|---|
| **metadata** | IMSLP metadata (raw vs. normalized + tempo/genre glosses), IMSLP site search baseline | `bm25_meta`, `bm25_meta_norm`, `imslp_search` |
| **wikipedia** | Wikipedia article for the work (+ composer lead): *external* evidence | `bm25_wiki_only`, `bm25_meta_wiki` |
| **multimodal** | A local vision model (gemma3 via Ollama, free) describes the score pages, with and without the title: *internal* evidence | `bm25_mm_ollama`, `bm25_mm_ollama_blind` |
| **combined** | All fields in one run | `bm25_all` |

The retrieval model is **BM25F written from scratch** (`pianoir/bm25.py`), and the website runs the same
algorithm in JavaScript (`docs/assets/js/bm25.js`). A test checks that both produce identical rankings.

---

## Quick start

```bash
pip3 install -r requirements.txt        # python3 3.9+
python3 -m pianoir status               # what data exists, which stages are runnable
python3 -m pianoir search --query "water imagery"
python3 -m pytest -q tests
```

Everything is plain files (CSV / JSON / JSONL) in `data/`.

## Repository layout

```
pianoir/            python3 package  (python3 -m pianoir <command>)
  config.py         paths, runs, BM25 parameters
  imslp.py          IMSLP API client, wikitext/HTML parsers, score-selection rule
  gather.py         seed CSV -> data/corpus/works.jsonl
  lexicon.py        multilingual tempo dictionary, expression & genre glosses
  text.py, bm25.py  tokenizer + BM25F
  fields.py         builds per-work fields (meta_raw, meta_norm, wiki, mm_*)
  search.py         runs queries -> data/runs/<run>.json + .trec
  baseline.py       IMSLP site-search baseline
  judging.py        pooling, terminal judging tool, qrels import
  evaluate.py       P@k, nDCG@k, AP, RR, judged@k per run and query category
  judge_server.py   local judging app (judge-ui); page in judge_static/
  wikipedia.py      Wikipedia enrichment
  pdfs.py           opt-in PDF download, thumbnails
  multimodal.py     local Ollama score descriptions (no API key) + comparison sheet
  export_site.py    writes docs/data/*.json; merges records from the Add tab
data/
  seed/works_seed.csv        the collection: 79 works + 21 single pieces of sets = 100 documents
  queries/queries.json       the 10 submitted queries + narratives (1-3 scale)
  judgments/submitted_annotations.csv   the 51 submitted grades, justifications, description checks
  corpus/works.jsonl         the 100 searchable documents (generated)
  corpus/parents.jsonl       sets whose pieces are documents (fetched, not searched)
  enrich/*.jsonl             wikipedia / mm_* evidence (generated)
  runs/                      ranked results per run (generated)
  judgments/pool_*.csv       pools to judge                   <- YOU GRADE (or use judge-ui)
  judgments/mm_review.*      your ratings of the model descriptions (judge-ui)
  qrels/qrels.json           merged judgments (generated from pools)
  eval/summary.{json,md}     metrics (generated; summary.md pastes into the report)
  pdfs/                      the score PDFs used by the collection (committed) + manifest.csv
docs/               GitHub Pages site (static HTML/CSS/JS)
tests/
```

## Collection, queries and the submitted sample

The 10 queries, narratives and 51 graded annotations from the submitted sample
(`SampleQueriesAndAnnotations.pdf`) are the evaluation set. The queries are in
`data/queries/queries.json` and the annotations in `data/judgments/submitted_annotations.csv`, already
imported into `data/qrels/`. Every annotated piece is in the collection. Each row of `works_seed.csv` has
a `role`:

* `work`: one IMSLP page = one document (79).
* `excerpt`: one piece of a set, e.g. `chopin-prelude-op28-15` from *Preludes, Op.28* (21). `part_match`
  picks its line from the set's movement list, and `pdf_pages` says where it is in the set's PDF.
* `parent`: the set itself, fetched for its metadata and PDF but not searched (14).

`pdf_pages` (e.g. `3-24`, 1-based PDF pages) marks where the music is. It is required for pieces of a
set, and optional but recommended for whole works so covers, prefaces and editor notes are skipped.
Set it by clicking pages in judge-ui's **Pages** tab, which writes it to the seed CSV.

Rows starting with `#` are disabled: 12 works not in the annotations, kept so they can be switched back on.

## Workflow

Every stage follows the same loop: **enrich → search → pool → judge → import → evaluate → export-site**.
`pool --stage X` includes runs from X and all earlier stages. It keeps existing judgments, so you only
grade the new (query, work) pairs a stage brings up (`new_in_this_pool=yes`).

### Judging app (easiest way to grade)

```bash
python3 -m pianoir judge-ui      # opens http://127.0.0.1:8765 -- Ctrl+C to stop
```

A local web app, separate from the public site because it writes files. Everything saves as you select save. This is primarily to make things easier to preview all at once while making judgements. Also allows us to see how many documents are left to grade.

* **Relevance**: pick a stage and a query, then grade each pooled work 1–3 next to the query's
  narrative, the rendered score pages, the IMSLP metadata and the Wikipedia extract. Add a justification
  and the evidence you used. Keys: `1`–`3` grade, `Enter` save and next, `J`/`K` move, `←`/`→` turn
  pages. To avoid bias, the list is shuffled and hides which runs found each work by default. The
  model's descriptions are hidden too, because they are system output. Saves to
  `data/qrels/qrels.json` and `.trec`, so `import-judgments` isn't needed. Pools are computed live,
  so run `search` first.
* **Pages**: click the first and last page of the music for each document (pieces of sets, then
  whole works); saves `pdf_pages` to `data/seed/works_seed.csv`.
* **Descriptions**: the pages gemma3 saw (listed per description), next to its title-given and blind descriptions (shown
  as A/B until you save). Rate each for accuracy, specificity and hallucination, and pick the better
  one. Saves to `data/judgments/mm_review.json` and `.csv`, and shows running averages.
* **Rankings**: every run's top 10 for a query side by side, coloured by your grades, with P@10,
  nDCG@10 and judged@10. Below that, means over all judged queries, overall and by query category.
  Click any cell to judge that work. These numbers are a live preview; `evaluate` writes the official ones.

The terminal tool (`judge`) and grading the pool CSV in a spreadsheet still work too.

### 1. Metadata

```bash
python3 -m pianoir gather                 # already done: 100 documents, cached in data/cache/
python3 -m pianoir stats                  # era balance, missing scores, non-solo flags
python3 -m pianoir search --stage metadata
python3 -m pianoir baseline               # IMSLP's own search, mapped onto the corpus
python3 -m pianoir pool --stage metadata  # -> data/judgments/pool_metadata.csv (top 10 of each run)
python3 -m pianoir judge-ui              # grade in the browser (saves to qrels directly)
#   or: judge / a spreadsheet on the pool CSV, then import-judgments <csv>
python3 -m pianoir evaluate
python3 -m pianoir export-site
```

### 2. Wikipedia (external evidence)

```bash
export PIANOIR_CONTACT="stevenson.al@northeastern.edu"  # optional: Wikimedia throttles anonymous bots
python3 -m pianoir wikipedia              # -> data/enrich/wikipedia.jsonl, lists works with no article
python3 -m pianoir search --stage wikipedia && python3 -m pianoir pool --stage wikipedia
# judge the new rows, then import-judgments / evaluate / export-site
```
Check the `match=search` rows by hand. They come from a heuristic, and the `match` field shows where
each article came from.

### 3. Multimodal descriptions (internal evidence)

```bash
python3 -m pianoir download-pdfs          # writes data/pdfs/manifest.csv, shows how many are missing
python3 -m pianoir download-pdfs --open 10   # opens the next 10 IMSLP download pages in your browser
python3 -m pianoir import-pdfs ~/Downloads   # copies the saved PDFs to data/pdfs/<work_id>.pdf
python3 -m pianoir thumbs                 # re-render card thumbnails from the PDFs
brew install ollama && ollama pull gemma3      # free local vision model: no account, no API key
python3 -m pianoir describe --limit 10          # title + composer given  -> mm_ollama
python3 -m pianoir describe --blind --limit 10  # pages only              -> mm_ollama_blind
python3 -m pianoir describe --redo              # describe again after changing pdf_pages or --pages
python3 -m pianoir compare-descriptions mm_ollama mm_ollama_blind   # side-by-side accuracy rubric sheet
python3 -m pianoir search --stage multimodal && python3 -m pianoir pool --stage multimodal
```
IMSLP serves files only to a real browser: a script gets a "JavaScript is required" page instead of
the PDF. So the PDFs are downloaded in your browser, where you also accept IMSLP's disclaimer. Keep
IMSLP's filename when saving, and `import-pdfs` matches each file to its work. Files you renamed to
`<work_id>.pdf` are picked up too. `data/pdfs/manifest.csv` lists every link and filename.

Each description sees `--pages` pages (default 4) spread across the music: the first page of the
`pdf_pages` range, then evenly spaced pages to its last page (without `pdf_pages`: first music page to
the end of the PDF). So later movements count too, e.g. the Moonlight Sonata's *Presto agitato*. Each
record lists the PDF pages it used.

The descriptions run entirely on your machine (about 40 s per document with 4 pages on a 16 GB Mac), so
nothing in the project needs a paid service. The blind run is the control: when the model is told the
title, it tends to describe what it *knows* about the piece (e.g. invented tempo markings) rather than
what is printed. A gap between the two runs measures that. To try another free model, run e.g.
`describe --model gemma3:12b --name mm_gemma12b`, then add a run for that field in `config.py`.
(Homebrew Ollama 0.40 cannot load `qwen2.5vl`, which is why gemma3 is the default.)
`--blind` hides the title and composer from the model, so its description has to come from the notation.
The printed title on page 1 can still give it away.

### 4. Combined

```bash
python3 -m pianoir search --stage combined && python3 -m pianoir pool --stage combined
python3 -m pianoir import-judgments data/judgments/pool_combined.csv && python3 -m pianoir evaluate
python3 -m pianoir export-site
```

## Relevance scale and metrics

Grades 1–3, as in the submitted sample: 3 = very relevant, 2 = somewhat relevant, 1 = not relevant
(`GRADE_MIN`/`GRADE_MAX` in config). For binary metrics (P@k, AP, RR), grade ≥ 2 counts as relevant
(`RELEVANT_THRESHOLD`). nDCG uses gain 2^(g−1)−1, so a 3 is worth three times a 2. Because unjudged documents count as
non-relevant, `evaluate` also reports **judged@10** so stages with incomplete pools can still be compared fairly.
`data/runs/*.trec` and `data/qrels/qrels.trec` follow the standard TREC formats, so `trec_eval` or
`ir_measures` work too.

## Website (GitHub Pages)

Push the repo, then go to **Settings → Pages → Deploy from branch → `main` / `docs`**.
To preview locally:

```bash
python3 -m http.server -d docs 8000
```

* **Home**: overview of the evidence stages plus a `[ SELECT A SAMPLE QUERY ]` demo that replays the exported runs as cards, with a run switcher.
* **Explore**: live BM25F in the browser, with field toggles, weights, k1/b, and an era filter.
* **Reports**: query types, narratives, judged results with justifications, and metrics by run and by category.
* **Add a score**: search IMSLP from the browser, apply the score-selection rule, and download a JSON record.
  Save the PDF next to it with the same name, then run `python3 -m pianoir add-record <file>.json`.

Re-run `python3 -m pianoir export-site` after any change to the data.

## Score-selection rule (one PDF per work)

Only files in IMSLP's *Sheet Music* section **before** "Arrangements and Transcriptions" are considered,
which excludes transcriptions. Candidates are ranked by these criteria in order. Each one only breaks
ties left by the criteria above it (`pianoir/imslp.py: score_quality, choose_best_score`):

1. **Complete score** of the whole work (not "Selections", "Part", "No. 3").
2. **Printed, not handwritten**: the IMSLP *Image Type* is not "Manuscript Scan", *and* the description,
   publisher info, misc. notes and file name do not mention manuscript / autograph / holograph /
   facsimile / copyist / Stichvorlage. IMSLP often files a facsimile as a "Normal Scan", so the keyword
   check is needed.
3. **Modern engraving**: typeset (newly engraved), or published in or after `SCORE_MODERN_YEAR` (1850).
   An unknown year ranks below that, and older prints rank last. Plate numbers are ignored when reading
   the year. Set `PREFER_MODERN_EDITIONS = False` in `config.py` to skip this step.
4. **Most downloads**: this is the popularity signal. IMSLP's star ratings are filled in by JavaScript
   in the browser, so every page the API returns shows 0.0/10 and ratings can't be used.

Each chosen file records why it won in `score.selection` (e.g. `complete, printed, modern print (1892),
5242 downloads`). `python3 -m pianoir stats` summarises the picks. To override a pick, add a row
`id,file_index,notes` to `data/seed/score_overrides.csv` (the file index is the `#NNNNN` number on
IMSLP), then run `python3 -m pianoir gather --refresh`. The next three candidates are stored in
`alt_scores`. The Add tab on the site uses the same rule.

## Known limitations / barriers

* IMSLP search is literal, so the seed CSV pins exact page titles for works whose lookup failed.
* Documents are IMSLP work pages, except where the annotations grade one piece of a set (Raindrop
  Prelude, Winter Wind, Reflets dans l'eau...): those pieces are documents of their own, built from the
  set's IMSLP page (their own movement line and key) plus the piece's own Wikipedia article where one
  exists. Two annotated sets also keep a piece as a separate document (Kinderszenen / Träumerei, Chopin
  Sonata No.2 / Marche funèbre), so those overlap.
* Pieces of a set share the set's PDF. Until their `pdf_pages` are filled in, the score viewer opens the
  set and `describe` skips them, because the set's first pages are a different piece.
* Only a few IMSLP pages link to Wikipedia themselves. The rest rely on the search heuristic and on
  `wikipedia_overrides.csv` (every annotated document is pinned to the article its quotes come from).
* "Contemporary" works on IMSLP are mostly early 20th century, because later works are still under copyright.
* **Lexicon bias:** the glosses in `lexicon.py` were written by hand, and some (e.g. *barcarolle → water*)
  overlap directly with sample queries, so `bm25_meta_norm` partly measures the lexicon author's
  knowledge. Report this honestly, or freeze the lexicon before writing the final queries, or ablate the
  `GENRE` glosses on their own.
