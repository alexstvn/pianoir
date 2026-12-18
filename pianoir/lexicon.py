"""Music vocabulary for document/query processing.

TEMPO: multilingual tempo words -> a canonical tempo class. Composers wrote
in Italian, German, French, English... so "Langsam", "Lent" and "Adagio" must
all land in the same "slow" bucket. Used for metadata normalization.

EXPRESSION: character markings -> plain-English glosses, so a query like
"gentle, sweet" can match a score marked "dolce".

GENRE: genre words that appear in titles -> descriptive glosses (e.g. a
barcarolle is a boat song -> water imagery).

Glosses are appended to the `meta_norm` field, never replacing the
original words, so the raw-vs-enriched comparison stays clean.

Extend these freely -- they are part of your document-processing contribution.
"""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

from .util import fold_accents

# canonical classes, ordered slow -> fast
TEMPO_CLASSES = ["very_slow", "slow", "moderate", "fast", "very_fast"]

TEMPO: Dict[str, str] = {
    # Italian
    "grave": "very_slow", "largo": "very_slow", "larghissimo": "very_slow", "lento": "very_slow",
    "adagio": "slow", "adagietto": "slow", "larghetto": "slow", "andante": "slow",
    "andantino": "moderate", "moderato": "moderate", "allegretto": "moderate", "comodo": "moderate",
    "tempo di minuetto": "moderate", "maestoso": "moderate",
    "allegro": "fast", "vivace": "fast", "vivo": "fast", "animato": "fast", "con moto": "fast",
    "presto": "very_fast", "prestissimo": "very_fast", "molto allegro": "very_fast", "vivacissimo": "very_fast",
    # German
    "sehr langsam": "very_slow", "langsam": "slow", "getragen": "slow", "innig": "slow",
    "mässig": "moderate", "massig": "moderate", "gemächlich": "moderate", "gemachlich": "moderate",
    "bewegt": "fast", "lebhaft": "fast", "rasch": "fast", "schnell": "fast", "frisch": "fast",
    "sehr schnell": "very_fast", "sehr rasch": "very_fast", "äusserst rasch": "very_fast",
    # French
    "très lent": "very_slow", "tres lent": "very_slow", "lent": "slow", "lentement": "slow",
    "modéré": "moderate", "modere": "moderate", "modérément": "moderate", "sans lenteur": "moderate",
    "animé": "fast", "anime": "fast", "vif": "fast", "rapide": "fast", "vite": "fast",
    "très vif": "very_fast", "tres vif": "very_fast", "très rapide": "very_fast",
    # English (Joplin, Beach, ...)
    "slowly": "slow", "slow": "slow", "not fast": "moderate", "moderately": "moderate",
    "fast": "fast", "quickly": "fast", "lively": "fast", "very fast": "very_fast",
}

TEMPO_GLOSS = {
    "very_slow": "tempo_very_slow very slow slow broad",
    "slow": "tempo_slow slow",
    "moderate": "tempo_moderate moderate medium",
    "fast": "tempo_fast fast quick lively",
    "very_fast": "tempo_very_fast very fast quick virtuosic",
}

EXPRESSION: Dict[str, str] = {
    "dolce": "sweet gentle tender", "dolcissimo": "very sweet gentle tender",
    "cantabile": "singing lyrical melodic", "espressivo": "expressive", "espress": "expressive",
    "legato": "smooth connected", "leggiero": "light delicate", "leggierissimo": "very light delicate",
    "agitato": "agitated restless stormy", "appassionato": "passionate", "con fuoco": "fiery passionate",
    "furioso": "furious violent", "tempestoso": "stormy tempestuous", "feroce": "fierce",
    "lugubre": "mournful gloomy dark", "doloroso": "sorrowful sad", "mesto": "sad melancholy",
    "lamentoso": "lamenting sad", "triste": "sad melancholy", "malinconico": "melancholy",
    "scherzando": "playful joking", "giocoso": "playful merry", "grazioso": "graceful",
    "tranquillo": "calm peaceful tranquil", "calmo": "calm peaceful", "sereno": "serene calm",
    "misterioso": "mysterious", "religioso": "religious solemn", "pesante": "heavy weighty",
    "marcato": "marked accented", "martellato": "hammered percussive", "brillante": "brilliant virtuosic",
    "bravura": "virtuosic showy", "capriccioso": "capricious whimsical", "rubato": "flexible tempo",
    "sotto voce": "quiet hushed", "pianissimo": "very quiet soft", "fortissimo": "very loud",
    "morendo": "dying away", "smorzando": "dying away", "perdendosi": "fading away",
    "barbaro": "barbaric primitive percussive",
    # German / French expression words
    "zart": "tender delicate", "innig": "heartfelt intimate", "kräftig": "strong vigorous",
    "doux": "sweet gentle soft", "très doux": "very soft gentle", "expressif": "expressive",
    "léger": "light delicate", "leger": "light delicate", "lointain": "distant faraway",
    "rêveur": "dreamy", "reveur": "dreamy", "mélancolique": "melancholy", "lourd": "heavy",
    "en dehors": "melody brought out", "comme une cloche": "bell-like bells",
}

GENRE: Dict[str, str] = {
    "barcarolle": "boat song gondola water venetian lilting", "barcarola": "boat song water",
    "gondellied": "gondola boat song water venetian",
    "nocturne": "night nocturnal dreamy lyrical", "berceuse": "lullaby cradle song gentle",
    "wiegenlied": "lullaby cradle song", "lullaby": "cradle song gentle",
    "etude": "study technical virtuosic", "étude": "study technical virtuosic",
    "toccata": "virtuosic rapid motoric", "rhapsody": "rhapsodic free virtuosic folk",
    "mazurka": "polish folk dance triple meter", "polonaise": "polish dance stately heroic",
    "waltz": "dance triple meter", "valse": "waltz dance triple meter", "walzer": "waltz dance",
    "minuet": "baroque classical dance triple meter", "menuet": "minuet dance",
    "gigue": "baroque dance lively compound meter", "gavotte": "baroque dance",
    "sarabande": "slow baroque dance", "allemande": "baroque dance", "courante": "baroque dance",
    "bourree": "baroque dance lively", "bourrée": "baroque dance lively", "passepied": "baroque dance",
    "forlane": "baroque dance", "rigaudon": "baroque dance lively", "pavane": "slow stately renaissance dance",
    "suite": "set of dances", "partita": "baroque suite dances", "prelude": "prelude short free",
    "fugue": "fugue contrapuntal polyphonic", "invention": "two-part counterpoint contrapuntal",
    "sinfonia": "three-part counterpoint", "variations": "theme and variations",
    "sonata": "sonata multi-movement", "sonatina": "small sonata easy pedagogical",
    "bagatelle": "short light piece", "impromptu": "improvisatory character piece",
    "intermezzo": "intimate character piece", "ballade": "narrative dramatic story",
    "rag": "ragtime syncopated american dance", "humoresque": "humorous whimsical",
    "fantasia": "free improvisatory", "fantasie": "free improvisatory", "fantaisie": "free improvisatory",
    "dance": "dance", "dances": "dance", "tanz": "dance", "tänze": "dances", "danse": "dance",
    "folk": "folk", "hungarian": "folk hungarian", "romanian": "folk romanian", "czech": "folk czech",
    "slåtter": "norwegian peasant folk dances fiddle", "slatter": "norwegian peasant folk dances",
    "jeux d'eau": "water fountains", "eau": "water", "ondine": "water nymph water",
    "reflets": "reflections water", "barque": "boat ocean water", "océan": "ocean sea water",
    "ocean": "sea water", "jardins sous la pluie": "rain gardens water", "pluie": "rain water",
    "cathédrale engloutie": "sunken cathedral sea water bells", "cloches": "bells",
    "kinderszenen": "childhood scenes children", "children": "childhood children",
    "seasons": "seasons nature months", "jahr": "year seasons months",
}

ERA_GLOSS = {
    "baroque": "baroque 17th 18th century",
    "classical": "classical 18th century",
    "romantic": "romantic 19th century",
    "early romantic": "romantic early 19th century",
    "late romantic": "late romantic 19th century",
    "early 20th century": "20th century modern early twentieth",
    "modern": "modern 20th century",
    "impressionist": "impressionist impressionism french",
}


def _phrase_re(term: str) -> "re.Pattern":
    return re.compile(r"(?<![a-z])" + re.escape(fold_accents(term).lower()) + r"(?![a-z])")


_TEMPO_RE: List[Tuple["re.Pattern", str, str]] = sorted(
    [(_phrase_re(t), t, c) for t, c in TEMPO.items()], key=lambda x: -len(x[1]))
_EXPR_RE = [(_phrase_re(t), t, g) for t, g in EXPRESSION.items()]
_GENRE_RE = [(_phrase_re(t), t, g) for t, g in GENRE.items()]


def find_tempo_terms(text: str) -> List[Tuple[str, str]]:
    """[(term, tempo_class)] found in text; longest terms win ('molto allegro' over 'allegro')."""
    t = fold_accents(text).lower()
    found, taken = [], []
    for rx, term, cls in _TEMPO_RE:
        for m in rx.finditer(t):
            if any(a <= m.start() < b for a, b in taken):
                continue
            taken.append((m.start(), m.end()))
            found.append((term, cls))
    return found


def find_expression_terms(text: str) -> List[Tuple[str, str]]:
    t = fold_accents(text).lower()
    return [(term, g) for rx, term, g in _EXPR_RE if rx.search(t)]


def gloss(text: str) -> str:
    """Append English glosses for tempo/expression/genre vocabulary found in text."""
    t = fold_accents(text).lower()
    out = []
    for term, cls in find_tempo_terms(text):
        out.append(TEMPO_GLOSS[cls])
    for rx, term, g in _EXPR_RE + _GENRE_RE:
        if rx.search(t):
            out.append(g)
    for k, g in ERA_GLOSS.items():
        if k in t:
            out.append(g)
    return " ".join(out)
