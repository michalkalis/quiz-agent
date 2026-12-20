"""READ-ONLY gate pass for the kids trial (see gates.sh). Writes gates.json: per question the kids length check
and the gates-v2 record (verdict, reasons, language findings, fact-check findings)."""
import asyncio
import json
import logging
from collections import Counter
from pathlib import Path

from quiz_shared.models.question import Question

from app.corpus.qa_gates import QaGates
from app.kids_check import length_violation

RUN = Path(__file__).parent
logging.basicConfig(level=logging.WARNING)


class NoPaidBudget:
    """Stands in for the DB spend counter: refuses every reservation, so the paid gate can never run."""
    cap_cents = 0.0
    estimate_cents = 0.0

    async def reserve(self, *_a, **_k):
        raise RuntimeError("read-only trial: paid fact-check disabled")

    async def settle(self, *_a, **_k):
        raise RuntimeError("read-only trial: paid fact-check disabled")


async def main():
    qs = [Question.model_validate(r) for r in json.loads((RUN / "questions.json").read_text())]
    gates = QaGates(NoPaidBudget(), subscription_factcheck=True, paid_sample=0.0)
    outcomes = await gates.check(qs)
    res = []
    for q in qs:
        o = outcomes[q.id]
        length = length_violation(q, q.age_band)
        verdict = "pass" if o.passed and not length else "hold"
        reasons = ([f"kids_length:{length}"] if length else []) + o.reasons
        res.append({"id": q.id, "pilot_id": q.generation_metadata.extra.get("pilot_id"), "age_band": q.age_band,
                    "category": q.category, "verdict": verdict, "reasons": reasons, "gates_v2": o.record})
    (RUN / "gates.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    print("verdicts:", Counter(r["verdict"] for r in res))
    print("reasons:", Counter(x.split(":")[0] for r in res for x in r["reasons"]))
    print("paid spend cents:", gates.cost_cents, "spot checks:", gates.spot_checks)
    for r in res:
        if r["verdict"] != "pass":
            print("HOLD", r["pilot_id"], r["reasons"])


asyncio.run(main())
