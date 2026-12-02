"""#238 — question QA gates, F2: is `source_excerpt` really in the fetched source?

Deterministic. Both texts are normalised (Unicode form, case, diacritics,
quotes, dashes, whitespace); an exact hit after that is a match. Otherwise the best-matching
window of the source is compared word by word, so a dropped comma or a small
copy edit still matches while a fragment that is not on the page does not.
An excerpt with "..." is checked part by part; every part must be found.

`MATCH_THRESHOLD` is a starting point: the plan says the eval sets it.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

MATCH_THRESHOLD = 0.9
_MIN_PART_WORDS = 3  # shorter "..." pieces carry no evidence on their own

_TRANSLATE = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
    " ": " ", " ": " ",
})


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_TRANSLATE).lower()
    # Fold diacritics: generated excerpts often drop them ("Kascak" for "Kaščák").
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip()


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text)


@dataclass(frozen=True)
class ExcerptCheck:
    found: bool
    score: float  # worst part's best similarity, 0..1


def _part_score(part: str, source: str, source_words: list[str]) -> float:
    if part in source:
        return 1.0
    words = _words(part)
    if not words:
        return 1.0
    n = len(words)
    first = {}
    for i, w in enumerate(source_words):
        first.setdefault(w, []).append(i)
    # Anchor on the excerpt's rarest words in the source: a window that
    # matches well almost always contains one of them, and it keeps the number
    # of windows small on long pages.
    present = [(len(first[w]), off, w) for off, w in enumerate(words) if w in first]
    starts = set()
    for _, offset, w in sorted(present)[:3]:
        for pos in first[w]:
            if pos - offset >= 0:
                starts.add(pos - offset)
    best = 0.0
    target = " ".join(words)
    for s in starts:
        window = " ".join(source_words[s:s + n])
        best = max(best, SequenceMatcher(None, target, window, autojunk=False).ratio())
        if best >= 1.0:
            break
    return best


def check_excerpt(excerpt: str, source_text: str, threshold: float = MATCH_THRESHOLD) -> ExcerptCheck:
    source = normalise(source_text)
    source_words = _words(source)
    parts = [p.strip() for p in re.split(r"\.\.\.|…", normalise(excerpt))]
    parts = [p for p in parts if len(_words(p)) >= _MIN_PART_WORDS] or [normalise(excerpt)]
    score = min(_part_score(p, source, source_words) for p in parts)
    return ExcerptCheck(found=score >= threshold, score=round(score, 3))
