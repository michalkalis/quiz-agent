"""Regression set for #238 — question QA gates.

Every case is a question that was `approved` in prod and still carried a
fact, language or source error (`docs/research/question-qa-root-cause-2026-10-25.md`:
18 confirmed defects; plus the 32 further `hold` records from the second #210
content review). Two dropped findings are false-alarm controls: no gate may
flag them.

Each case names the gate(s) that must catch it. A gate that is not built yet
leaves its cases as strict expected-fails naming the plan step; when that step
lands it registers its gate in `BUILT_GATES` and the cases flip to real passes
(strict xfail turns an unexpected pass into a failure, so nothing flips silently).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from app.generation.language_gate import FAIL, combine
from app.verification.source_quality import classify_source

FIXTURES = Path(__file__).parents[1] / "fixtures/qa_gates_238"
CASES = json.loads((FIXTURES / "regression_cases.json").read_text())
# The language gate's model findings, recorded by the live step-4 eval
# (scripts/eval_language_gate_238.py --record, configured NATURALNESS model via
# the subscription route). Replayed here so the set stays offline; a row
# without a recording counts as "model gave no verdict".
MODEL_FINDINGS = json.loads((FIXTURES / "language_model_findings.json").read_text())

# gate -> plan step (docs/issues/issue-238-question-qa-gates.md, "Poradie krokov")
PLAN_STEP = {
    "source_quality": "step 2 (F2/F3 source fetch + source quality)",
    "excerpt": "step 2 (F2/F3 source fetch + source quality)",
    "fact_check": "step 3 (F1 whole-question fact-check)",
    "confidence": "step 3 (F3 confidence floor 0.9)",
    "language": "step 4 (F4 language gate on all fields)",
    "approval_hash": "step 5 (F5 approval tied to exact text)",
}


def _source_quality(question: dict) -> list[str]:
    q = classify_source(question["source_url"])
    return [f"source is a banned kind: {q.kind}"] if q.banned else []


def _language(question: dict) -> list[str]:
    verdict = combine(question, MODEL_FINDINGS.get(question["id"][:8]))
    return verdict.findings if verdict.status == FAIL else []


# gate -> function(question row) -> list of findings. Filled as steps land.
# The excerpt gate needs the fetched page, so it is covered by
# test_source_fetch.py / test_excerpt_check.py, not by this offline set.
BUILT_GATES: dict[str, Callable[[dict], list[str]]] = {
    "source_quality": _source_quality,
    "language": _language,
}


def _findings(question: dict) -> list[str]:
    return [f for gate in BUILT_GATES.values() for f in gate(question)]


def _param(case: dict):
    built = [g for g in case["gates"] if g in BUILT_GATES]
    marks = []
    if case["kind"] != "control" and not built:
        steps = sorted({PLAN_STEP[g] for g in case["gates"]})
        marks.append(
            pytest.mark.xfail(
                strict=True, reason="gate not built yet: " + "; ".join(steps)
            )
        )
    elif built == ["language"] and case["question"]["language"] not in ("sk", "cs"):
        # F4 is the sk/cs gate; English wording has no gate in the plan yet.
        marks.append(pytest.mark.xfail(strict=True, reason="F4 covers sk/cs only"))
    return pytest.param(case, id=f"{case['kind']}-{case['case']}", marks=marks)


def test_regression_set_shape():
    """The set is the whole evidence base: 18 defects, 32 holds, 2 controls, all tagged."""
    kinds = [c["kind"] for c in CASES]
    assert (kinds.count("defect"), kinds.count("hold"), kinds.count("control")) == (
        18,
        32,
        2,
    )
    for c in CASES:
        if c["kind"] == "control":
            continue
        assert c["root_causes"] and set(c["root_causes"]) <= {
            "P1",
            "P2",
            "P3",
            "P4",
            "P5",
        }
        assert c["fixes"] and set(c["fixes"]) <= {f"F{i}" for i in range(1, 7)}
        assert c["gates"] and set(c["gates"]) <= set(PLAN_STEP)
        assert c["question"]["question"] and c["question"]["id"].startswith(c["case"])


@pytest.mark.parametrize("case", [_param(c) for c in CASES if c["kind"] != "control"])
def test_known_bad_question_is_caught(case):
    """A question that reached players with a real error must be flagged by its gate."""
    assert _findings(case["question"]), f"{case['case']}: {case['finding']}"


@pytest.mark.parametrize("case", [_param(c) for c in CASES if c["kind"] == "control"])
def test_false_alarm_control_is_not_flagged(case):
    """Dropped findings were true facts: flagging them would demote good questions."""
    assert not _findings(case["question"]), case["finding"]
