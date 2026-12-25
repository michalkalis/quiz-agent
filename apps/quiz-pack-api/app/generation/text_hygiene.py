"""#238 — question QA gates, step 4 (F4): deterministic text hygiene for sk/cs.

Cheap checks over every field a player sees or hears, no model:

- a field that stops without closing punctuation: an unfinished sentence, or a
  leftover fragment glued after the last sentence (prod 300aafa6: "… je málo.
  ďalej MHD");
- doubled spaces and a space before punctuation;
- an answer in the instrumental case when the question asks in another case
  (prod d4d813af "Aké budú?" → "sladkými"; 35b0ccf3 "Cez koľko?" → "štyrmi");
- for sk/cs translations of an English question: numbers, years and units
  must match the English parent (a translation can add its own error even
  when the English facts are verified). Proper names are not checked here:
  on 2,919 approved prod translations a name check flagged 25-68 % of rows,
  because names are rightly translated (Earth/Zem, Hungary/Maďarsko, Nobel
  Prize/Nobelova cena); the model gate reads the names in context.

Each function returns a list of plain-language findings; empty = clean.
Nothing here is wired into the importer or approval yet (that is step 5).
"""

from __future__ import annotations

import re
from collections.abc import Mapping

LANGUAGES = ("sk", "cs")

_CLOSERS = "\"'”“„«»)]’"
_TERMINAL = ".?!…"

# Words that make an instrumental answer the right one: instrumental question
# words, "how" (answered "klepotaním zobákom") and prepositions that govern it.
_INSTRUMENTAL_ASKERS = {
    "čím",
    "kým",
    "akým",
    "akými",
    "akou",
    "ktorým",
    "ktorými",
    "ktorou",
    "koľkými",
    "jakým",
    "jakými",
    "jakou",
    "kterým",
    "kterými",
    "kterou",
    "kolika",
    "ako",
    "jak",
    "s",
    "so",
    "se",
    "nad",
    "pod",
    "pred",
    "před",
    "za",
    "medzi",
    "mezi",
}
_INSTRUMENTAL_NUMERALS = {
    "dvoma",
    "dvomi",
    "troma",
    "tromi",
    "štyrmi",
    "piatimi",
    "šiestimi",
    "dvěma",
    "třemi",
    "čtyřmi",
    "pěti",
    "šesti",
}
_INSTRUMENTAL_ENDING = re.compile(r"(ými|ími)$")
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def answer_text(row: Mapping) -> str:
    """The answer as the player hears it (MCQ key → option text)."""
    answer = str(row.get("correct_answer") or "")
    return str((row.get("possible_answers") or {}).get(answer, answer))


def visible_fields(row: Mapping) -> dict[str, str]:
    """Every player-visible text field of a question row, by name."""
    fields = {"question": row.get("question") or "", "answer": answer_text(row)}
    for key, text in sorted((row.get("possible_answers") or {}).items()):
        fields[f"option {key}"] = text or ""
    fields["explanation"] = row.get("explanation") or ""
    return {k: str(v) for k, v in fields.items() if v}


def _ending_findings(name: str, text: str) -> list[str]:
    stripped = text.rstrip().rstrip(_CLOSERS)
    if not stripped or stripped[-1] in _TERMINAL:
        return []
    tail = re.split(r"[.?!…]\s+", stripped)[-1]
    if tail != stripped and len(tail.split()) <= 3:
        return [f"{name}: leftover fragment after the last sentence: “{tail}”"]
    return [
        f"{name}: unfinished sentence (no closing punctuation): “…{stripped[-30:]}”"
    ]


def _spacing_findings(name: str, text: str) -> list[str]:
    found = []
    if "  " in text:
        found.append(f"{name}: doubled space")
    if re.search(r"\S \s*[,.?!;:]", text):
        found.append(f"{name}: space before punctuation")
    return found


def case_agreement_findings(row: Mapping) -> list[str]:
    """Instrumental answer to a question that does not ask in the instrumental."""
    question = (row.get("question") or "").strip()
    last = re.split(r"[.:]\s+", question)[-1].lower()
    asked = set(_WORD.findall(last))
    words = _WORD.findall(answer_text(row).lower())
    if not words or asked & _INSTRUMENTAL_ASKERS:
        return []
    first = words[0]
    if first in _INSTRUMENTAL_NUMERALS or (
        len(words) == 1 and _INSTRUMENTAL_ENDING.search(first)
    ):
        return [
            (
                f"answer: “{words[0]}” is in the instrumental case, "
                f"which does not fit the question “{last}”"
            )
        ]
    return []


def hygiene_findings(row: Mapping) -> list[str]:
    """All deterministic hygiene findings for one sk/cs question row."""
    if row.get("language") not in LANGUAGES:
        return []
    found: list[str] = []
    for name, text in visible_fields(row).items():
        found += _spacing_findings(name, text)
        if name in ("question", "explanation"):
            found += _ending_findings(name, text)
    return found + case_agreement_findings(row)


# ── Translations: facts the translation must carry over unchanged ──

_NUMBER = re.compile(r"\d{1,3}(?:[ \u00a0\u202f,.]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")
_UNIT = re.compile(
    r"(\d)\s?(km/h|km²|km|cm|mm|m²|kg|mg|ml|mph|°C|°F|%|kW|MW|GB|MB|ha)(?![\w/])"
)
_DECADE = re.compile(r"\b\d{1,2}(\d0)s\b")


def _numbers(text: str) -> set[str]:
    """Digits of every number; a decade ("1970s") counts as its short form
    ("70", as in sk "v 70. rokoch" / cs "v 70. letech"); the first decade of
    a century ("1900s") is written as the century, so it is not compared."""
    text = _DECADE.sub(lambda m: "" if m[1] == "00" else m[1], text)
    return {re.sub(r"\D", "", n) for n in _NUMBER.findall(text)}


def _units(text: str) -> set[str]:
    return {u for _, u in _UNIT.findall(text)}


def _joined(row: Mapping) -> str:
    return "\n".join(visible_fields(row).values())


def translation_parity_findings(english: Mapping, translation: Mapping) -> list[str]:
    """Numbers, years and units of the English parent that the sk/cs
    translation lost or changed."""
    en, tr = _joined(english), _joined(translation)
    found = [
        f"translation lacks the number {n}" for n in sorted(_numbers(en) - _numbers(tr))
    ]
    found += [
        f"translation lacks the unit {u}" for u in sorted(_units(en) - _units(tr))
    ]
    return found
