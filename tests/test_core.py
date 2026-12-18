import math
import subprocess
import json
import shutil

import pytest

from pianoir.bm25 import BM25F
from pianoir.evaluate import per_query
from pianoir.imslp import choose_best_score, clean_wikitext, composer_from_title, key_name, parse_work_info
from pianoir.lexicon import find_tempo_terms, gloss
from pianoir.text import tokenize


def test_tokenize_folds_accents_stems_and_drops_stopwords():
    assert tokenize("Les jeux d'eaux à la Villa d'Este pieces") == ["les", "jeux", "d", "eaux", "la", "villa", "d", "este"]
    assert tokenize("Études for piano") == ["etude"]
    assert tokenize("melodies") == ["melody"]


def test_bm25_single_field_matches_okapi():
    docs = {"a": {"f": "water water fountain"}, "b": {"f": "fire"}, "c": {"f": "water"}}
    idx = BM25F(docs, {"f": 1.0}, k1=1.2, b=0.75)
    n, df = 3, 2
    idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
    avg = (3 + 1 + 1) / 3
    tf = 2 / (1 - 0.75 + 0.75 * 3 / avg)
    assert idx.score("a", ["water"]) == pytest.approx(idf * tf / (1.2 + tf))
    assert [d for d, _ in idx.search("water")] == ["c", "a"] or [d for d, _ in idx.search("water")] == ["a", "c"]
    assert idx.search("nothing") == []


def test_field_weights_change_ranking():
    docs = {"t": {"title": "barcarolle", "body": ""}, "b": {"title": "", "body": "barcarolle"}}
    assert BM25F(docs, {"title": 3, "body": 1}).search("barcarolle")[0][0] == "t"
    assert BM25F(docs, {"title": 1, "body": 3}).search("barcarolle")[0][0] == "b"


def test_tempo_lexicon_multilingual():
    terms = dict(find_tempo_terms("Sehr langsam ... Lent ... Molto allegro"))
    assert terms["sehr langsam"] == "very_slow"
    assert terms["lent"] == "slow"
    assert terms["molto allegro"] == "very_fast"
    assert "allegro" not in terms  # longest match wins
    assert "water" in gloss("Barcarolle in F-sharp major")


def test_wikitext_cleaning():
    assert key_name("g") == "G minor"
    assert key_name("Eb") == "E-flat major"
    assert key_name("f#") == "F-sharp minor"
    assert clean_wikitext("{{LinkEd|Karl|Klindworth|1830|1916}}") == "Karl Klindworth"
    assert clean_wikitext("[[Foo|Bar]]<br>baz") == "Bar; baz"
    assert composer_from_title("Ballade No.1, Op.23 (Chopin, Frédéric)") == "Frédéric Chopin"
    wi = parse_work_info("x\n| *****WORK INFO*****\n|Work Title=Ballade\n|Key={{Key|g}}\n| *****COMMENTS***** =")
    assert wi["Work Title"] == "Ballade" and wi["Key"] == "{{Key|g}}"


def test_score_selection_prefers_complete_printed_popular():
    base = {"rating": None, "num_ratings": 0}
    files = [
        dict(base, file_index=1, description="Complete Score", image_type="Manuscript Scan", downloads=9000),
        dict(base, file_index=2, description="Complete Score", image_type="Normal Scan", downloads=500),
        dict(base, file_index=3, description="Selections", image_type="Normal Scan", downloads=99999),
        dict(base, file_index=4, description="Complete Score", image_type="Normal Scan", downloads=800),
    ]
    best, alts = choose_best_score(files)
    assert best["file_index"] == 4
    assert [f["file_index"] for f in alts] == [2, 1, 3]



def test_score_selection_quality_tiers():
    def f(i, dl, **kw):
        d = dict(file_index=i, description="Complete Score", image_type="Normal Scan", downloads=dl,
                 publisher="", misc_notes="", pdf_url="", rating=0.0, num_ratings=0)
        d.update(kw)
        return d
    files = [
        f(1, 9000, publisher="Leipzig: Breitkopf, 1840. Plate 1878."),          # older print; plate isn't a year
        f(2, 9999, misc_notes="Facsimile of the autograph"),                   # manuscript by keyword
        f(3, 50, image_type="Typeset"),                                         # typeset -> modern
        f(4, 700, publisher="New York: Schirmer, 1905."),                       # modern print
        f(5, 600, pdf_url="https://imslp.org/images/x/Four_Sketches.pdf", publisher="Boston, 1892."),
    ]
    best, alts = choose_best_score(files)
    assert files[0]["quality"]["year"] == 1840 and files[0]["quality"]["modern"] == 0
    assert files[4]["quality"]["printed"]                                       # "Sketches" is a title word
    assert [best["file_index"]] + [x["file_index"] for x in alts] == [4, 5, 3, 1]
    best, _ = choose_best_score(files, pin=2)
    assert best["file_index"] == 2 and best["selection"] == "pinned by hand"

def test_metrics():
    judged = {"a": 5, "b": 3, "c": 1, "d": 4}
    m = per_query(["a", "c", "b", "x"], judged, ks=(2,))
    assert m["P@2"] == 0.5
    assert m["RR"] == 1.0
    assert m["judged@2"] == 1.0
    assert m["AP"] == pytest.approx((1 / 1 + 2 / 3) / 3)  # d (relevant) never retrieved
    assert 0 < m["nDCG@2"] < 1


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_tokenizer_and_bm25_match_python(tmp_path):
    """The browser port must rank exactly like Python."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    docs = {"a": {"t": "Jeux d'eau, water fountains", "w": "Ravel"},
            "b": {"t": "Études", "w": "water water rain"}, "c": {"t": "Barcarolle", "w": "boat songs"}}
    weights = {"t": 2.0, "w": 1.0}
    script = tmp_path / "t.js"
    script.write_text(
        (root / "docs/assets/js/bm25.js").read_text() +
        "\nconsole.log(JSON.stringify({tok: BM25.tokenize(%s), hits: new BM25.BM25F(%s, %s).search(%s, 5).map(h => [h.id, h.score])}));"
        % (json.dumps("Études d'eau pieces melodies"), json.dumps(docs), json.dumps(weights), json.dumps("water songs")))
    out = json.loads(subprocess.check_output(["node", str(script)]))
    assert out["tok"] == tokenize("Études d'eau pieces melodies")
    py = BM25F(docs, weights).search("water songs", 5)
    assert [h[0] for h in out["hits"]] == [d for d, _ in py]
    for (_, js), (_, p) in zip(out["hits"], py):
        assert js == pytest.approx(p)


def test_stages_and_runs_consistent():
    from pianoir import config
    assert config.STAGES == ["metadata", "wikipedia", "multimodal", "combined"]
    assert all(r["stage"] in config.STAGES for r in config.RUNS.values())
