"""Live trial of the explanation repair on the comparison run's pulled rows (subscription only)."""
import asyncio, json, sys
from pathlib import Path
from quiz_shared.models.question import Question
from app.corpus import qa_gates as gates
from app.corpus.explanation_repair import explanation_only, repair_and_recheck

RUN = Path(sys.argv[1]); OUT = Path(sys.argv[2])

class NoBudget:
    cap_cents = 0.0; estimate_cents = 0.0
    async def reserve(self, *a): return None
    async def settle(self, *a): return None

async def main():
    rows = {json.loads(l)["id"]: json.loads(l) for l in (RUN / "check-input.jsonl").open()}
    res = [json.loads(l) for l in (RUN / "check-results.jsonl").open()]
    fails = [r for r in res if r["verdict"] == "fail"]
    todo = [r for r in fails if explanation_only(r["findings"])]
    print(f"pulled {len(fails)}, explanation-only {len(todo)}", flush=True)
    g = gates.QaGates(NoBudget(), subscription_factcheck=True, paid_sample=0.0, repair_explanations=True)
    done = {json.loads(l)["id"] for l in OUT.open()} if OUT.exists() else set()
    with OUT.open("a") as out:
        for r in todo:
            if r["id"] in done: continue
            q = Question.model_validate(rows[r["id"]])
            before = q.explanation
            record = {"fact_check": {"verdict": "fail", "findings": r["findings"]}}
            reason = await repair_and_recheck(g, q, record, g._subscription.check)
            note = record["explanation_repair"]
            out.write(json.dumps({"id": q.id, "language": q.language, "question": q.question,
                "answer": q.correct_answer, "findings": r["findings"], "before": before,
                "after": q.explanation if reason is None else note.get("attempt"),
                "status": note["status"], "recheck_reason": note.get("recheck_reason"),
                "recheck_findings": note.get("recheck_findings")}, ensure_ascii=False) + "\n"); out.flush()
            print(q.language, note["status"], note.get("recheck_reason"), flush=True)
    print("repairs", g.repairs, flush=True)
asyncio.run(main())
