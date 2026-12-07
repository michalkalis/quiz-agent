"""Founder decision 2026-12-07: no more letters A-D as MCQ labels.

The speech recogniser confused B / C / D on the founder's recordings. So:
- options are plain numbers -> the voice reads ORDINAL words ("Prvá: asi 30.
  Druhá: asi 300."), the screen keeps "1".."4" (builds in the field);
- options are ordinals -> labels are numbers; "druhá" could then mean the value
  or the slot, so it only resolves when it IS an option's own text;
- everything else -> numbers as before.
An ambiguous answer stays unmatched (the player is asked again), never guessed.
"""

from types import SimpleNamespace

import pytest

from app.client_capabilities import OPTION_LABELS
from app.evaluation.mcq_matcher import (
    label_scheme,
    match_option,
    option_labels,
    spoken_label,
)
from app.tts.spoken_text import spoken_question_text

CARDINAL = {"a": "asi 30", "b": "asi 300", "c": "asi 3 000", "d": "asi 30 000"}
ORDINAL_SK = {"a": "prvý", "b": "druhý", "c": "tretí", "d": "štvrtý"}
ORDINAL_EN = {"a": "1st", "b": "2nd", "c": "3rd", "d": "4th"}
TEXT = {"a": "Paríž", "b": "Londýn", "c": "Berlín", "d": "Madrid"}
NUMBERED = {"a": "1", "b": "2", "c": "3", "d": "4"}

ORDINAL_WORDS = {
    "sk": ["Prvá", "Druhá", "Tretia", "Štvrtá"],
    "cs": ["První", "Druhá", "Třetí", "Čtvrtá"],
    "en": ["First", "Second", "Third", "Fourth"],
    "uk": ["Перша", "Друга", "Третя", "Четверта"],
}
COUNTING_WORDS = {
    "sk": ["Jedna", "Dva", "Tri", "Štyri"],
    "cs": ["Jedna", "Dva", "Tři", "Čtyři"],
    "en": ["One", "Two", "Three", "Four"],
    "uk": ["Один", "Два", "Три", "Чотири"],
}


def test_the_screen_label_is_always_a_digit_so_shipped_builds_keep_working():
    for options in (CARDINAL, ORDINAL_SK, ORDINAL_EN, TEXT):
        assert option_labels(options) == NUMBERED


def test_scheme_per_option_kind():
    assert label_scheme(CARDINAL) == "ordinals"
    assert label_scheme(ORDINAL_SK) == "ordinal_options"
    assert label_scheme(ORDINAL_EN) == "ordinal_options"
    assert label_scheme(TEXT) == "numbers"
    # a name that merely contains an ordinal is text, not an ordinal option
    assert label_scheme({"a": "Karol Štvrtý", "b": "Ľudovít Štúr"}) == "numbers"


@pytest.mark.parametrize("lang", ["sk", "cs", "en", "uk"])
def test_voice_words_for_cardinal_options_are_ordinals(lang):
    words = [spoken_label(str(i), lang, ordinal=True) for i in (1, 2, 3, 4)]
    assert words == ORDINAL_WORDS[lang]
    # and counting words stay what they were for every other question
    assert [spoken_label(str(i), lang) for i in (1, 2, 3, 4)] == COUNTING_WORDS[lang]


@pytest.mark.parametrize(
    "lang,options,first",
    [
        ("sk", CARDINAL, "Prvá: asi 30. Druhá: asi 300. Tretia: asi 3 000."),
        ("cs", CARDINAL, "První: asi 30. Druhá: asi 300. Třetí: asi 3 000."),
        ("en", CARDINAL, "First: asi 30. Second: asi 300. Third: asi 3 000."),
        ("uk", CARDINAL, "Перша: asi 30. Друга: asi 300. Третя: asi 3 000."),
        ("sk", ORDINAL_SK, "Jedna: prvý. Dva: druhý."),
        ("sk", TEXT, "Jedna: Paríž. Dva: Londýn."),
    ],
)
def test_question_audio_reads_the_label_for_the_option_kind(lang, options, first):
    session = SimpleNamespace(language=lang, client_capabilities=[OPTION_LABELS])
    assert first in spoken_question_text("Otázka?", options, session)


def test_session_without_option_labels_hears_the_raw_keys_as_before():
    session = SimpleNamespace(language="sk", client_capabilities=[])
    assert spoken_question_text("Otázka?", CARDINAL, session).startswith(
        "Otázka? a: asi 30. b: asi 300."
    )


@pytest.mark.parametrize(
    "said,key",
    [
        ("asi 300", "b"),  # the value (number words only bridge up to ten)
        ("druhá", "b"),  # ordinal directive == the label the voice read
        ("the second one", "b"),
        ("tretia", "c"),
        ("béčko", "b"),  # old builds still show letters
    ],
)
def test_cardinal_options_resolve_value_ordinal_and_letter(said, key):
    assert match_option(said, CARDINAL) == key


def test_a_bare_cardinal_is_a_value_never_a_slot_when_options_are_numbers():
    options = {"a": "2", "b": "30", "c": "300", "d": "4"}
    assert match_option("dva", options) == "a"
    unmatched = {"a": "asi 30", "b": "asi 300", "c": "7", "d": "8"}
    assert match_option("dva", unmatched) is None


@pytest.mark.parametrize(
    "said,key",
    [
        ("dva", "b"),  # cardinal -> slot
        ("dvojka", "b"),
        ("tri", "c"),
        ("druhý", "b"),  # an ordinal that IS an option's value
        ("tretí", "c"),
        ("béčko", "b"),
    ],
)
def test_ordinal_options_resolve_cardinals_as_slots_and_ordinals_as_values(said, key):
    assert match_option(said, ORDINAL_SK) == key


def test_ordinal_options_in_english():
    assert match_option("two", ORDINAL_EN) == "b"
    assert match_option("3rd", ORDINAL_EN) == "c"


def test_an_ordinal_that_is_no_options_text_stays_unmatched():
    """ "druhá" could be the value or the slot: never guess, ask again."""
    options = {"a": "prvý", "b": "tretí", "c": "piaty", "d": "šiesty"}
    assert label_scheme(options) == "ordinal_options"
    assert match_option("štvrtá", options) is None
