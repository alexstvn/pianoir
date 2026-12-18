# Score PDFs

These are the score files used by the collection, one per IMSLP work page, saved as
`<id>.pdf`. They are included so the collection can be checked without downloading anything.
A piece taken from a set (for example the "Raindrop" Prelude) uses its set's PDF, at the page
range given by `pdf_pages` in `data/seed/works_seed.csv`.

**Source.** Every file was downloaded from [IMSLP](https://imslp.org). `manifest.csv` lists, for
each PDF, the IMSLP download page (`download_page`), IMSLP's original filename and its file number
(`#NNNNN` on IMSLP). The edition, editor and publisher of each file are in `data/corpus/works.jsonl`
(the `score` field) and on the IMSLP page.

**Copyright.** The files are public domain on IMSLP, except a few modern typeset editions that their
editors released under Creative Commons licenses, which allow non-commercial sharing with credit:

| PDF | License on IMSLP |
|---|---|
| `schumann-kinderszenen.pdf` | CC Attribution-NonCommercial 3.0 |
| `chopin-nocturnes-op9.pdf` | CC Attribution-NonCommercial 3.0 |
| `dvorak-humoresques.pdf` | CC Attribution-NonCommercial-ShareAlike 3.0 |
| `debussy-suite-bergamasque.pdf` | CC Attribution-ShareAlike 4.0 |

Credit for these goes to the editors named on each file's IMSLP page (linked in `manifest.csv`).
They are shared here unchanged, for non-commercial coursework.
