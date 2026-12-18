"""Internal evidence -- a local vision-language model describes the *score pages*.

Everything runs on your own machine through Ollama: no account, no API key, no cost.
  brew install ollama && ollama pull gemma3      (gemma3 = 4B, ~3 GB; ~20 s per work)
Any other Ollama vision model works with --model (e.g. gemma3:12b, llava, minicpm-v)
-- give it its own --name so the runs stay apart.

Each document: --pages N pages (default 4) are rendered to PNG and sent with a
fixed prompt asking for a JSON style description. The pages are spread across
the music, not just the opening: the first page of the range, then evenly spaced
pages up to its last page, so later movements (e.g. the Moonlight Sonata's
Presto agitato) are seen too. The range is the document's pdf_pages (set it in
judge-ui's Pages tab); without it, from the first music page to the end of the PDF.
Results:
  data/enrich/<name>.jsonl   {id, model, blind, pages[1-based], description{...}, text}
`text` (the descriptive fields joined) becomes the searchable field <name>.

--blind withholds title/composer from the prompt, so the description has to
come from the notation (the printed title on page 1 can still leak -- say so
in the report). By default the sighted run is saved as mm_ollama and the
blind run as mm_ollama_blind; comparing them shows how much of a description
comes from the page and how much from the model already knowing the piece.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import re
from typing import Dict, List, Optional

from . import config
from .pdfs import first_music_page, page_count, render_page
from .util import log, pdf_path, pdf_range, pdf_start, read_jsonl, write_jsonl

PROMPT = """You are a music theorist looking at pages sampled from a solo piano score, in order
(the first page of the music, then pages from later in the piece).
{context}
Describe the piece *as evidenced by the notation on these pages*. Do not invent
facts you cannot see; say "unclear" when unsure.

Return only a JSON object with these keys:
  "tempo_markings":    list of tempo/expression words printed on the page
  "tempo_character":   one of very_slow, slow, moderate, fast, very_fast, unclear
  "meter_and_rhythm":  short phrase (e.g. "3/4 dance rhythm, dotted figures")
  "texture":           short phrase (e.g. "melody over arpeggiated left hand")
  "harmony_and_key":   short phrase
  "technical_demands": short phrase (e.g. "rapid octaves, wide leaps")
  "difficulty":        one of beginner, intermediate, advanced, virtuosic
  "mood_and_imagery":  1-2 sentences on the mood or imagery the music suggests
  "style_period":      Baroque, Classical, Romantic, Impressionist, 20th century, or unclear
  "genre_guess":       short phrase (e.g. "nocturne", "baroque dance movement")
  "summary":           2-3 sentence style description a pianist would find useful
"""

TEXT_KEYS = ["tempo_markings", "tempo_character", "meter_and_rhythm", "texture", "harmony_and_key",
             "technical_demands", "difficulty", "mood_and_imagery", "style_period", "genre_guess", "summary"]


def choose_pages(w: Dict, n: int) -> List[int]:
    """0-based pages to show the model: the first page of the music, then n-1 more spread evenly
    to the last page of the range (pdf_pages if set, else first music page .. end of the PDF)."""
    pdf = pdf_path(w)
    rng = pdf_range(w)
    if rng is None:
        rng = (first_music_page(pdf), page_count(pdf) - 1)
    a, b = rng[0], min(rng[1], page_count(pdf) - 1)
    if n <= 1 or b <= a:
        return [a]
    span = b - a + 1
    if span <= n:
        return list(range(a, b + 1))
    return sorted({a + round(i * (span - 1) / (n - 1)) for i in range(n)})


def _page_images(pdf, page_nos: List[int]) -> List[str]:
    out = []
    for p in page_nos:
        img = render_page(pdf, p, scale=1.6)
        if img is None:
            break
        img = img.convert("L")
        img.thumbnail((1600, 1600))
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        out.append(base64.standard_b64encode(buf.getvalue()).decode())
    return out


def _parse_json(text: str) -> Dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in model output")
    return json.loads(m.group(0))


# ------------------------------------------------------------------ backend
class OllamaBackend:
    def __init__(self, model: Optional[str] = None, host: str = "http://localhost:11434"):
        import requests
        self.requests = requests
        self.model = model or "gemma3"  # qwen2.5vl fails to load on Homebrew Ollama 0.40.x
        self.host = host

    def describe(self, images: List[str], prompt: str) -> Dict:
        r = self.requests.post(self.host + "/api/generate", timeout=600, json={
            "model": self.model, "prompt": prompt, "images": images,
            "stream": False, "format": "json", "options": {"temperature": 0},
        })
        if r.status_code == 404:  # Ollama's answer when the model hasn't been pulled
            raise RuntimeError("Ollama has no model '%s' -- run: ollama pull %s" % (self.model, self.model))
        if not r.ok:  # Ollama puts the real reason in the body, e.g. a model that won't load
            try:
                msg = r.json().get("error", r.text)
            except ValueError:
                msg = r.text
            raise RuntimeError("Ollama %d: %s" % (r.status_code, msg.strip()[:300]))
        return _parse_json(r.json()["response"])


def describe(model=None, name=None, pages=4, only=None, limit=None, blind=False, redo=False) -> None:
    be = OllamaBackend(model)
    backend = "ollama"
    name = name or ("mm_ollama_blind" if blind else "mm_ollama")
    out_path = config.ENRICH_DIR / (name + ".jsonl")
    done = {r["id"]: r for r in read_jsonl(out_path)}
    redo_ids = set(done) if redo else set()  # --redo: describe again with the current page choice
    works = [w for w in read_jsonl(config.CORPUS_JSONL) if not only or w["id"] in only]
    works = [w for w in works if pdf_path(w).exists()]
    no_pages = [w["id"] for w in works if w.get("role") == "excerpt" and pdf_start(w) is None]
    if no_pages:  # its parent's first pages are a different piece -- describing them would be wrong
        log("Skipping %d pieces of sets until their pdf_pages are filled in (data/seed/works_seed.csv): %s"
            % (len(no_pages), ", ".join(no_pages)))
        works = [w for w in works if w["id"] not in no_pages]
    if limit:
        works = works[:limit]
    if not works:
        raise SystemExit("No PDFs in data/pdfs/ -- see `python -m pianoir download-pdfs`.")
    log("Describing %d works with %s (%s), blind=%s" % (len(works), backend, be.model, blind))
    for w in works:
        if w["id"] in done and w["id"] not in redo_ids:
            continue
        ctx = "" if blind else "The work is %s by %s." % (w["title"], w["composer"])
        try:
            page_nos = choose_pages(w, pages)
            desc = be.describe(_page_images(pdf_path(w), page_nos), PROMPT.format(context=ctx))
        except Exception as e:
            log("  %-32s !! %s" % (w["id"], e))
            continue
        parts = []
        for k in TEXT_KEYS:
            v = desc.get(k, "")
            parts.append(" ".join(v) if isinstance(v, list) else str(v))
        done[w["id"]] = {"id": w["id"], "model": be.model, "backend": backend, "blind": blind,
                         "pages": [p + 1 for p in page_nos],
                         "description": desc, "text": " ".join(p for p in parts if p and p != "unclear")}
        write_jsonl(out_path, [done[k] for k in sorted(done)])  # save as we go
        log("  %-32s pp.%-16s %s" % (w["id"], ",".join(str(p + 1) for p in page_nos), str(desc.get("summary", ""))[:70]))
    log("-> %s" % out_path)


def comparison_sheet(names: List[str]) -> None:
    """CSV for judging description appropriateness side by side."""
    sets = {n: {r["id"]: r for r in read_jsonl(config.ENRICH_DIR / (n + ".jsonl"))} for n in names}
    works = {w["id"]: w for w in read_jsonl(config.CORPUS_JSONL)}
    ids = sorted(set.intersection(*[set(s) for s in sets.values()])) if sets else []
    path = config.JUDGMENTS_DIR / ("mm_compare_%s.csv" % "_vs_".join(names))
    with path.open("w", encoding="utf-8", newline="") as f:
        wr = csv.writer(f)
        head = ["work_id", "title", "composer", "imslp_url"]
        for n in names:
            head += [n + "_summary", n + "_tempo", n + "_mood",
                     n + "_accuracy(1-5)", n + "_specificity(1-5)", n + "_hallucination(y/n)"]
        wr.writerow(head + ["preferred", "notes"])
        for i in ids:
            w = works.get(i, {})
            row = [i, w.get("title"), w.get("composer"), w.get("imslp_url")]
            for n in names:
                d = sets[n][i]["description"]
                row += [d.get("summary", ""), d.get("tempo_character", ""), d.get("mood_and_imagery", ""), "", "", ""]
            wr.writerow(row + ["", ""])
    log("%d works described by all of %s -> %s" % (len(ids), names, path))
