"""gen/<category>.json (writers) -> questions-<category>.json in the pilots' import format (Question model, deterministic ids).
Validates every row with the shared Question model; fails loud on a missing source or a bad row."""
import json
import sys
import uuid
from pathlib import Path

RUN = Path(__file__).parent
REPO = RUN.parents[3]
sys.path[:0] = [str(REPO / "apps/quiz-pack-api"), str(REPO / "packages/shared")]
from quiz_shared.models.question import Question
from app.kids_check import length_violation

FLOW = "kids-batch-sk-2026-12-20"
out, bad = [], []
cats = sys.argv[1:]  # merge.py <category>... -> questions-<first category>.json
for cat in cats:
    for w in json.loads((RUN / "gen" / f"{cat}.json").read_text()):
        band = w["age_band"]
        if not (w.get("source_url") and w.get("source_excerpt")):
            bad.append(f"{w.get('pilot_id')}: no source")
        row = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"trubbo/{FLOW}/{w['pilot_id']}")),
            "question": w["question"], "topic": w["topic"], "category": w["category"],
            "difficulty": w["difficulty"], "language": "sk", "age_band": band, "age_appropriate": "all",
            "explanation": w["explanation"], "source": "generated",
            "source_url": w["source_url"], "source_excerpt": w["source_excerpt"],
            "tags": ["family", FLOW, w["pilot_id"]],
            "generation_metadata": {"model": "claude-opus-5-5 (subscription session)", "pipeline": "kids",
                                    "generation_flow": FLOW, "extra": {"pilot_id": w["pilot_id"], "shape": w.get("shape")}},
            "type": w["type"], "possible_answers": w.get("possible_answers") or None,
            "correct_answer": w["correct_answer"], "alternative_answers": w.get("alternative_answers") or [],
        }
        try:
            v = length_violation(Question.model_validate(row), band)
            if v:
                bad.append(f"{w.get('pilot_id')}: kids_length {v}")
        except Exception as e:  # noqa: BLE001
            bad.append(f"{w.get('pilot_id')}: {e}")
        out.append(row)
if bad:
    sys.exit("BAD ROWS:\n" + "\n".join(bad))
out_path = RUN / f"questions-{cats[0]}.json"
out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
print(len(out), "questions ->", out_path)
