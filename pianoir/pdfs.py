"""Score PDFs and card thumbnails.

Getting the PDFs (needed for multimodal descriptions)
----------------------------------------------------
IMSLP serves files only to a real browser: a script that requests a PDF gets
a "JavaScript is required" redirect page instead. That browser check is
deliberate, so this project does not try to get around it. Instead:

  1. python -m pianoir download-pdfs --open 10
       opens the IMSLP download page of the next 10 missing scores in your
       browser; accept the disclaimer there and save each PDF (keep IMSLP's
       filename, e.g. "IMSLP97194-PMLP19078-....pdf" -- anywhere is fine,
       e.g. ~/Downloads)
  2. python -m pianoir import-pdfs ~/Downloads
       matches the downloaded files to works by their IMSLP filename and
       copies them to data/pdfs/<work_id>.pdf

data/pdfs/manifest.csv lists every work's download page, IMSLP filename and
target name. PDFs are git-ignored (large); thumbnails in docs/thumbs/ are
committed.
"""
from __future__ import annotations

import csv
import io
import re
import shutil
from pathlib import Path
from typing import List, Optional
from urllib.parse import unquote

from . import config
from .util import PoliteSession, fold_accents, log, pdf_path, pdf_start, read_jsonl


def _imslp_filename(score: dict) -> str:
    """'PMLP02982-Goldberg_Variations_(facsimile).pdf' from the score's pdf_url."""
    return unquote((score or {}).get("pdf_url", "").rsplit("/", 1)[-1])


def _norm_name(name: str) -> str:
    """Normalise a filename the way browsers may have changed it (spaces, ' (1)' suffixes, case)."""
    stem, _, ext = unquote(name).rpartition(".")
    stem = re.sub(r"\s*\(\d+\)$", "", stem or ext)  # "file (1).pdf" -> "file"
    return fold_accents(stem).replace(" ", "_").lower()


def _by_pdf(works) -> dict:
    """One entry per PDF file: excerpts (pieces of a set) share their parent's file."""
    out = {}
    for w in works:
        pid = w.get("pdf_id") or w["id"]
        e = out.setdefault(pid, {"pdf_id": pid, "score": w.get("score"), "alt_scores": w.get("alt_scores") or [],
                                 "docs": [], "excerpts": []})
        e["docs"].append(w["id"])
        if w.get("role") == "excerpt":
            e["excerpts"].append(w)
    return out


def write_manifest(works) -> None:
    path = config.PDF_DIR / "manifest.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pdf_id", "have_pdf", "save_as", "download_page", "imslp_filename",
                    "file_index", "pages", "downloads", "documents", "excerpt_pages_to_fill"])
        for pid, e in _by_pdf(works).items():
            s = e["score"] or {}
            have = (config.PDF_DIR / (pid + ".pdf")).exists()
            todo = " ".join(x["id"] for x in e["excerpts"] if pdf_start(x) is None)
            w.writerow([pid, "yes" if have else "", "data/pdfs/%s.pdf" % pid, s.get("download_page", ""),
                        _imslp_filename(s), s.get("file_index", ""), s.get("pages", ""), s.get("downloads", ""),
                        " ".join(e["docs"]), todo])
    log("Manifest of score links -> %s" % path)


def download_pdfs(open_n: int = 0, only: Optional[List[str]] = None) -> None:
    """Write the manifest and, with open_n, open the next missing download pages in the browser."""
    import webbrowser
    works = [w for w in read_jsonl(config.CORPUS_JSONL) if not only or w["id"] in only]
    write_manifest(read_jsonl(config.CORPUS_JSONL))
    files = list(_by_pdf(works).values())
    missing = [e for e in files if not (config.PDF_DIR / (e["pdf_id"] + ".pdf")).exists() and e["score"]]
    log("%d of %d score PDFs are in %s; %d missing." % (len(files) - len(missing), len(files),
                                                         config.PDF_DIR, len(missing)))
    for e in missing:
        log("  missing %-32s %s" % (e["pdf_id"], e["score"]["download_page"]))
    if not open_n:
        log(__doc__)
        return
    for e in missing[:open_n]:
        log("  opening %-32s %s" % (e["pdf_id"], e["score"]["download_page"]))
        webbrowser.open(e["score"]["download_page"])
    log("\nSave each PDF with IMSLP's filename, then run:  python -m pianoir import-pdfs ~/Downloads")


def import_pdfs(folder: str) -> None:
    """Copy browser-downloaded PDFs into data/pdfs/<work_id>.pdf, matched by IMSLP filename."""
    src = Path(folder).expanduser()
    works = read_jsonl(config.CORPUS_JSONL)
    by_name, by_index = {}, {}
    for e in _by_pdf(works).values():
        for sc in [e["score"]] + list(e["alt_scores"]):
            if not sc:
                continue
            hit = (e["pdf_id"], sc is e["score"])
            if sc.get("file_index"):
                by_index.setdefault(int(sc["file_index"]), hit)
            fn = _imslp_filename(sc)
            if fn:
                by_name.setdefault(_norm_name(fn), hit)
        by_name.setdefault(_norm_name(e["pdf_id"] + ".pdf"), (e["pdf_id"], True))  # already named <id>.pdf
    config.PDF_DIR.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in sorted(src.glob("*.pdf")):
        # IMSLP saves files as "IMSLP<file_index>-<original name>.pdf"; the index pins the exact score.
        m = re.match(r"IMSLP(\d+)-(.*)$", f.name)
        hit = by_index.get(int(m.group(1))) if m else None
        hit = hit or by_name.get(_norm_name(m.group(2) if m else f.name))
        if not hit:
            continue
        wid, is_main = hit
        out = config.PDF_DIR / (wid + ".pdf")
        if out.exists():
            continue
        with f.open("rb") as fh:
            if fh.read(5) != b"%PDF-":
                log("  skip %s (not a real PDF)" % f.name)
                continue
        shutil.copyfile(f, out)
        # delete file after copying, to avoid re-importing it on the next run
        f.unlink()

        n += 1
        log("  %-32s <- %s%s" % (wid, f.name, "" if is_main else "  (an alternative edition)"))
    log("Imported %d PDFs into %s" % (n, config.PDF_DIR))
    write_manifest(works)


def render_page(pdf_path, page_no: int = 0, scale: float = 2.0):
    """Render one PDF page to a PIL image (needs pypdfium2)."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        if page_no >= len(pdf):
            return None
        return pdf[page_no].render(scale=scale).to_pil()
    finally:
        pdf.close()


def page_count(pdf_path) -> int:
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        return len(pdf)
    finally:
        pdf.close()


def first_music_page(pdf_path, max_scan: int = 4) -> int:
    """Skip title/cover pages: pick the first page with lots of 'ink' (staff lines)."""
    try:
        from PIL import ImageStat
        best, best_ink = 0, -1.0
        for i in range(max_scan):
            img = render_page(pdf_path, i, scale=0.5)
            if img is None:
                break
            ink = 255 - ImageStat.Stat(img.convert("L")).mean[0]
            if ink > 18:  # a printed music page is clearly darker than a title page
                return i
            if ink > best_ink:
                best, best_ink = i, ink
        return best
    except Exception:
        return 0


def make_thumbs(width: int = 420) -> None:
    from PIL import Image
    config.THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    http = PoliteSession(delay=1.0)
    n_pdf = n_web = 0
    for w in read_jsonl(config.CORPUS_JSONL):
        out = config.THUMBS_DIR / (w["id"] + ".jpg")

        # If the thumbnail already exists, skip it. Otherwise, try to render it from the PDF if available; if not, fall back to IMSLP preview images.
        if out.exists():
            continue

        img = None
        pdf = pdf_path(w)
        parent_thumb = config.THUMBS_DIR / ((w.get("pdf_id") or "") + ".jpg")
        if w.get("role") == "excerpt" and pdf_start(w) is None and parent_thumb.exists():
            shutil.copyfile(parent_thumb, out)  # piece's pages not set yet: show the set's cover
            continue
        if pdf.exists():
            try:
                start = pdf_start(w)
                img = render_page(pdf, start if start is not None else first_music_page(pdf), scale=1.5)
                n_pdf += 1
            except ImportError:
                log("pypdfium2 not installed; falling back to IMSLP preview images")
        if img is None:
            s = w.get("score") or {}
            for url in (s.get("thumb_url"), s.get("preview_url")):
                if not url:
                    continue
                try:
                    r = http.get_bytes(url)
                    if r.headers.get("content-type", "").startswith("image/"):
                        img = Image.open(io.BytesIO(r.content))
                        n_web += 1
                        break
                except Exception as e:
                    log("  %s: %s" % (w["id"], e))
        if img is None:
            log("  %-32s no thumbnail source" % w["id"])
            continue
        img = img.convert("L")
        h = int(img.height * width / img.width)
        img.resize((width, h)).save(out, "JPEG", quality=72, optimize=True)
    log("Thumbnails: %d from PDFs, %d from IMSLP preview images -> %s" % (n_pdf, n_web, config.THUMBS_DIR))
