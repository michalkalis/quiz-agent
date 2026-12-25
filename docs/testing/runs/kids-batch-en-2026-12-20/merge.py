"""gen/<category>.json (writers) -> questions.json in the pilots' import format (Question model, deterministic ids).
Validates every row with the shared Question model and the kids length caps (`app.kids_check.length_violation`);
fails loud on a missing source, a bad row, a length violation or a repeated answer within a topic.
Usage: [CATS=a,b] merge.py [--check <category>]   (--check: validate one writer file and print its shape mix, write nothing)"""
import json
import os
import sys
import uuid
from collections import Counter
from pathlib import Path

RUN = Path(__file__).parent
REPO = RUN.parents[3]
sys.path[:0] = [str(REPO / "apps/quiz-pack-api"), str(REPO / "packages/shared")]
from app.kids_check import length_violation  # noqa: E402
from quiz_shared.models.question import Question  # noqa: E402

FLOW = "kids-batch-en-2026-12-20"
CATS = ("family-dinosaurs", "family-gross-but-true", "family-lego", "family-minecraft", "family-harry-potter",
        "family-spies-and-codes")
CATS = tuple(os.environ["CATS"].split(",")) if os.environ.get("CATS") else CATS  # import a band at a time
check = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--check" else None


def rows(cat):
    files = sorted((RUN / "gen").glob(f"{cat}*.json"))  # <cat>.json plus any top-up round <cat>-topup.json
    return [w for f in files for w in json.loads(f.read_text())]


out, bad = [], []
for cat in ([check] if check else CATS):
    answers = Counter()
    for w in rows(cat):
        pid = w.get("pilot_id")
        if not (w.get("source_url") and w.get("source_excerpt")):
            bad.append(f"{pid}: no source")
        row = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"trubbo/{FLOW}/{pid}")),
            "question": w["question"], "topic": w["topic"], "category": w["category"],
            "difficulty": w["difficulty"], "language": "en", "age_band": w["age_band"], "age_appropriate": "all",
            "explanation": w["explanation"], "source": "generated",
            "source_url": w["source_url"], "source_excerpt": w["source_excerpt"],
            "tags": ["family", FLOW, pid],
            "generation_metadata": {"model": "claude-opus-5-5 (subscription session)", "pipeline": "kids",
                                    "generation_flow": FLOW, "extra": {"pilot_id": pid, "shape": w.get("shape")}},
            "type": w["type"], "possible_answers": w.get("possible_answers") or None,
            "correct_answer": w["correct_answer"], "alternative_answers": w.get("alternative_answers") or [],
        }
        try:
            q = Question.model_validate(row)
            if (v := length_violation(q, q.age_band)):
                bad.append(f"{pid}: kids length {v}")
        except Exception as e:  # noqa: BLE001
            bad.append(f"{pid}: {e}")
        pa = w.get("possible_answers") or {}
        a = (pa.get(w["correct_answer"], w["correct_answer"]) if pa else w["correct_answer"]).strip().lower()
        if a not in ("yes", "no"):
            answers[a] += 1
        out.append(row)
    bad += [f"{cat}: answer '{a}' used {n}x" for a, n in answers.items() if n > 1]
    if check:
        sub = [r for r in out if r["category"] == cat]
        print(cat, len(sub), "shapes", Counter(r["generation_metadata"]["extra"]["shape"] for r in sub),
              "difficulty", Counter(r["difficulty"] for r in sub))
ids = Counter(r["id"] for r in out)
bad += [f"duplicate id {i}" for i, n in ids.items() if n > 1]
if bad:
    sys.exit("BAD ROWS:\n" + "\n".join(bad))
if not check:
    (RUN / "questions.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(len(out), "questions ->", RUN / "questions.json", Counter(r["category"] for r in out))
