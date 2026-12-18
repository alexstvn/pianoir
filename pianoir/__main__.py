"""Command line entry point:  python -m pianoir <command> [options]

metadata    gather | stats | search | baseline | pool | judge-ui | judge | import-judgments | evaluate
wikipedia   wikipedia  (then search/pool/evaluate again)
multimodal  download-pdfs --open N | import-pdfs | thumbs | describe [--blind] | compare-descriptions
any time    export-site | add-record | status
"""
from __future__ import annotations

import argparse
import sys
import warnings

warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")

from . import config


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="pianoir", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("gather", help="fetch IMSLP metadata for every seed work")
    s.add_argument("--only", nargs="*", help="work ids to (re)fetch")
    s.add_argument("--refresh", action="store_true", help="refetch works already in the corpus")

    sub.add_parser("stats", help="corpus summary (era balance, missing scores)")
    sub.add_parser("status", help="which stages have data on disk")

    s = sub.add_parser("search", help="run queries through BM25 runs")
    s.add_argument("--runs", nargs="*", help="run names from config.RUNS (default: every run whose fields exist)")
    s.add_argument("--stage", help="only runs of this evidence stage: %s" % ", ".join(config.STAGES))
    s.add_argument("--query", help="ad-hoc query text instead of queries.json")
    s.add_argument("-k", type=int, default=10)

    sub.add_parser("baseline", help="IMSLP site-search baseline run")

    s = sub.add_parser("pool", help="build judging pool CSV from top-k of runs")
    s.add_argument("--runs", nargs="*")
    s.add_argument("--stage", help="pool runs from this stage and all earlier ones")
    s.add_argument("--depth", type=int)
    s.add_argument("--name", default=None, help="pool file name (default pool_<stage>.csv)")

    s = sub.add_parser("judge-ui", help="local web app: grade pools, review descriptions, compare rankings")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true", help="don't open a browser tab")

    s = sub.add_parser("judge", help="interactive terminal judging of a pool CSV")
    s.add_argument("pool_csv")
    s.add_argument("--query", help="only this query id")

    s = sub.add_parser("import-judgments", help="merge graded pool CSV(s) into data/qrels/qrels.json")
    s.add_argument("csvs", nargs="+")

    s = sub.add_parser("evaluate", help="P@k, nDCG@k, AP, RR per run / query category")
    s.add_argument("--runs", nargs="*")

    s = sub.add_parser("wikipedia", help="attach Wikipedia text to each work")
    s.add_argument("--lang", default="en")
    s.add_argument("--refresh", action="store_true")

    s = sub.add_parser("download-pdfs", help="list missing score PDFs; --open N opens their IMSLP pages in your browser")
    s.add_argument("--open", type=int, default=0, metavar="N", help="open the next N missing download pages")
    s.add_argument("--only", nargs="*")

    s = sub.add_parser("import-pdfs", help="copy PDFs you downloaded in the browser into data/pdfs/")
    s.add_argument("folder", nargs="?", default="~/Downloads")

    s = sub.add_parser("thumbs", help="first-page thumbnails for the site cards")
    s.add_argument("--width", type=int, default=420)

    s = sub.add_parser("describe", help="multimodal style descriptions of score pages")
    s.add_argument("--backend", choices=["ollama"], default="ollama", help="local Ollama only (free, no API key)")
    s.add_argument("--model", help="Ollama model (default gemma3)")
    s.add_argument("--name", help="output field name (default mm_ollama, or mm_ollama_blind with --blind)")
    s.add_argument("--pages", type=int, default=4, help="pages per document, spread across its pdf_pages range")
    s.add_argument("--redo", action="store_true", help="describe again documents that already have a description")
    s.add_argument("--only", nargs="*", help="work ids (start with a small subset!)")
    s.add_argument("--limit", type=int, help="first N works only")
    s.add_argument("--blind", action="store_true", help="do not tell the model the title/composer")

    s = sub.add_parser("compare-descriptions", help="side-by-side sheet for judging description quality")
    s.add_argument("names", nargs="+", help="e.g. mm_ollama mm_ollama_blind")

    s = sub.add_parser("export-site", help="write docs/data/*.json for GitHub Pages")

    s = sub.add_parser("add-record", help="merge a JSON record exported from the site's Add tab")
    s.add_argument("json_files", nargs="+")

    a = p.parse_args(argv)

    if a.cmd == "gather":
        from .gather import gather
        gather(only=a.only, refresh=a.refresh)
    elif a.cmd == "stats":
        from .gather import corpus_stats
        corpus_stats()
    elif a.cmd == "status":
        from .search import print_status
        print_status()
    elif a.cmd == "search":
        from .search import run_search, adhoc
        if a.query:
            adhoc(a.query, a.runs, k=a.k)
        else:
            run_search(a.runs, stage=a.stage)
    elif a.cmd == "baseline":
        from .baseline import imslp_baseline
        imslp_baseline()
    elif a.cmd == "pool":
        from .judging import build_pool
        build_pool(a.runs, stage=a.stage, depth=a.depth, name=a.name)
    elif a.cmd == "judge-ui":
        from .judge_server import serve
        serve(port=a.port, open_browser=not a.no_browser)
    elif a.cmd == "judge":
        from .judging import interactive_judge
        interactive_judge(a.pool_csv, only_query=a.query)
    elif a.cmd == "import-judgments":
        from .judging import import_judgments
        import_judgments(a.csvs)
    elif a.cmd == "evaluate":
        from .evaluate import evaluate_all
        evaluate_all(a.runs)
    elif a.cmd == "wikipedia":
        from .wikipedia import enrich_wikipedia
        enrich_wikipedia(lang=a.lang, refresh=a.refresh)
    elif a.cmd == "download-pdfs":
        from .pdfs import download_pdfs
        download_pdfs(open_n=a.open, only=a.only)
    elif a.cmd == "import-pdfs":
        from .pdfs import import_pdfs
        import_pdfs(a.folder)
    elif a.cmd == "thumbs":
        from .pdfs import make_thumbs
        make_thumbs(width=a.width)
    elif a.cmd == "describe":
        from .multimodal import describe
        describe(model=a.model, name=a.name, pages=a.pages,
                 only=a.only, limit=a.limit, blind=a.blind, redo=a.redo)
    elif a.cmd == "compare-descriptions":
        from .multimodal import comparison_sheet
        comparison_sheet(a.names)
    elif a.cmd == "export-site":
        from .export_site import export_site
        export_site()
    elif a.cmd == "add-record":
        from .export_site import add_records
        add_records(a.json_files)


if __name__ == "__main__":
    sys.exit(main())
