"""gen/<category>.json (writers) -> questions.json in the pilots' import format (copy of kids-trial-2026-12-20/merge.py,
Czech, one file per topic). Validates every row with the shared Question model and fails loud on a missing source or a
bad row. Rows over the kids length caps (`app.kids_check.length_violation`) are left out and listed in length-held.json.
Usage: merge.py [round]   (round "t1" reads gen/t1-<category>.json for the top-up and writes questions-t1.json)"""
import json
import sys
import uuid
from collections import Counter
from pathlib import Path

RUN = Path(__file__).parent
REPO = RUN.parents[3]
sys.path[:0] = [str(REPO / "apps/quiz-pack-api"), str(REPO / "packages/shared")]
from app.kids_check import length_violation
from quiz_shared.models.question import Question

FLOW = "kids-batch-cs-2026-12-20"
CATS = ("family-dinosaurs", "family-gross-but-true", "family-lego", "family-minecraft", "family-harry-potter",
        "family-spies-and-codes")
rnd = sys.argv[1] if len(sys.argv) > 1 else ""
pre = f"{rnd}-" if rnd else ""
out, bad, held = [], [], []
for cat in CATS:
    path = RUN / "gen" / f"{pre}{cat}.json"
    if not path.exists():
        continue
    for w in json.loads(path.read_text()):
        if not (w.get("source_url") and w.get("source_excerpt")):
            bad.append(f"{w.get('pilot_id')}: no source")
        row = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"trubbo/{FLOW}/{w['pilot_id']}")),
            "question": w["question"], "topic": w["topic"], "category": w["category"],
            "difficulty": w["difficulty"], "language": "cs", "age_band": w["age_band"], "age_appropriate": "all",
            "explanation": w["explanation"], "source": "generated",
            "source_url": w["source_url"], "source_excerpt": w["source_excerpt"],
            "tags": ["family", FLOW, w["pilot_id"]],
            "generation_metadata": {"model": "claude-opus-5-5 (subscription session)", "pipeline": "kids",
                                    "generation_flow": FLOW, "extra": {"pilot_id": w["pilot_id"], "shape": w.get("shape")}},
            "type": w["type"], "possible_answers": w.get("possible_answers") or None,
            "correct_answer": w["correct_answer"], "alternative_answers": w.get("alternative_answers") or [],
        }
        try:
            q = Question.model_validate(row)
        except Exception as e:  # noqa: BLE001
            bad.append(f"{w.get('pilot_id')}: {e}")
            continue
        why = length_violation(q, q.age_band)
        if why:
            held.append({"pilot_id": w["pilot_id"], "reason": f"kids_length:{why}", "question": w["question"]})
            continue
        out.append(row)
if bad:
    sys.exit("BAD ROWS:\n" + "\n".join(bad))
(RUN / f"length-held{'-' + rnd if rnd else ''}.json").write_text(json.dumps(held, ensure_ascii=False, indent=1) + "\n")
(RUN / f"questions{'-' + rnd if rnd else ''}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
print(len(out), "questions;", len(held), "over length caps;", Counter(r["category"] for r in out))
for h in held:
    print("LENGTH", h["pilot_id"], h["reason"], h["question"])
