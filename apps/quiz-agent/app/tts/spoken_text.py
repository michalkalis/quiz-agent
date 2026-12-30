"""Compose the text that question TTS actually reads aloud.

The displayed question (``session.current_question_text``) stays stem-only;
MCQ options are appended here, at synthesis time only. Every synthesis path
(serve route + prefetch) must build the spoken text through this helper so
the TTS cache key matches across them.
"""

from typing import Any, Dict, Optional

from ..client_capabilities import OPTION_LABELS, has_capability
from ..emoji.library import spoken_pictures
from ..evaluation.mcq_matcher import label_scheme, option_labels, spoken_label


def spoken_question_text(
    question_text: str,
    possible_answers: Optional[Dict[str, Any]] = None,
    session: Any = None,
    media_url: Optional[str] = None,
) -> str:
    """Stem plus read-aloud MCQ options ("a: … b: …"); stem alone otherwise.

    #185 G: a session that declared ``option-labels`` hears the served labels
    its client displays, numbers in the counting form of the session language
    (sk "Jedna: … Dva: …", cs "… Tři: … Čtyři: …", en "One: … Two: …"), or as
    ordinal words when the options are numbers (sk "Prvá: asi 30. Druhá: …",
    en "First: … Second: …"; founder 2026-12-07). Every other
    session hears the keys exactly as before, so its text (and TTS cache key)
    is unchanged.

    #269: an emoji puzzle (known by its ``media_url``) starts with the names of
    its pictures, so it can be played without looking. Every caller passes the
    URL, or the warmed-up audio would not be the one the phone asks for.
    """
    if pictures := spoken_pictures(media_url):
        question_text = f"{pictures} {question_text}"
    if not possible_answers:
        return question_text
    labels: Dict[str, str] = {key: key for key in possible_answers}
    if has_capability(session, OPTION_LABELS):
        language = getattr(session, "language", None)
        ordinal = label_scheme(possible_answers) == "ordinals"
        labels = {
            key: spoken_label(label, language, ordinal)
            for key, label in option_labels(possible_answers).items()
        }
    options = ". ".join(
        f"{labels[key]}: {value}" for key, value in sorted(possible_answers.items())
    )
    return f"{question_text} {options}."
