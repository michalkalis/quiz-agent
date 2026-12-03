"""#256.2: `fact_checked` on the served question is true ONLY with a stored record.

The result card says "Verified" to the player. That claim is the product's
differentiation from assistants, so it must never be made without evidence:
the flag is derived from the pipeline's own fact-check record
(`generation_metadata.extra`), fail-closed, and reaches App Store clients too.
"""

import pytest
from quiz_shared.models.question import Question

from app.serializers import question_to_dict

SOURCE = "https://en.wikipedia.org/wiki/Paris"
CHECKED = {
    "factcheck_tier": "web",
    "verified": True,
    "verification_score": 0.9,
}


def make(extra=None, source=SOURCE, with_meta=True):
    return Question(
        id="q1",
        question="Capital of France?",
        type="text",
        correct_answer="Paris",
        topic="Geography",
        category="adults",
        difficulty="easy",
        source_url=source,
        generation_metadata={"model": "m", "extra": extra} if with_meta else None,
    )


def test_question_with_fact_check_record_is_marked():
    assert question_to_dict(make(CHECKED))["fact_checked"] is True


@pytest.mark.parametrize(
    "question",
    [
        make(CHECKED, source=None),
        make(CHECKED, source="  "),
        make(None, with_meta=False),
        make({}),
        make({**CHECKED, "factcheck_tier": "evergreen"}),
        make({**CHECKED, "verified": False}),
        make({**CHECKED, "verified": "yes"}),
        make({**CHECKED, "verification_score": 0.3}),
        make({**CHECKED, "verification_score": None}),
        make({**CHECKED, "held_for_review": True}),
    ],
    ids=[
        "no-source",
        "blank-source",
        "no-provenance",
        "empty-record",
        "evergreen-not-web-checked",
        "verdict-false",
        "verdict-not-bool",
        "low-confidence",
        "no-score",
        "held",
    ],
)
def test_question_without_trustworthy_record_is_not_marked(question):
    # Absent, never false/null: the wire for these stays as before.
    assert "fact_checked" not in question_to_dict(question)
