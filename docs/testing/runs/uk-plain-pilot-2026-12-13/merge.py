"""#261 plain-stem pilot: merge the reviewed Ukrainian questions into one file.

Input: t1..t15.json from run.sh. One self-review pass (plain wording, one
answer, natural Ukrainian, fact matches the source): DROP removes a question,
FIX replaces a field. Output: merged-uk.json, dropped.json, stats on stdout.
Nothing is imported anywhere. Usage (from apps/quiz-pack-api):
PYTHONPATH=. python ../../docs/testing/runs/uk-plain-pilot-2026-12-13/merge.py
"""

import json
import statistics
from pathlib import Path

from app.scoring import craft_guards

RUN = Path(__file__).parent
BASELINE = RUN.parent / "uk-corpus-2026-11-19" / "merged-uk.json"

DROP = {
    "476ebf3d": "same fact as 9cab0107 (croissant comes from Vienna), asked twice",
    "8f5b434e": "self-answering which-of-two comparison (Mercury or Venus hotter)",
}
FIX: dict[str, dict[str, str]] = {
    "fd193ebf": {  # word order read like a calque; source host typo
        "question": "Ванільний стручок — це плід якої квітки?",
        "correct_answer": "орхідеї",
        "source_url": "https://en.wikipedia.org/wiki/Vanilla_planifolia",
    },
    "71a97444": {"source_url": "https://en.wikipedia.org/wiki/Shrek_(character)"},
    "5b5f20fa": {"source_url": "https://en.wikipedia.org/wiki/Studio_Ghibli"},  # was a fandom wiki
    "9aa6be9e": {  # "небоксерське заняття" was clumsy
        "question": "На які заняття батько віддав малого Василя Ломаченка, щоб покращити роботу ніг?",
    },
}
EXPLANATION_FIX = {"9cab0107": ("«вієнуазрі»", "«в'єнуазрі»")}


def stats(stems: list[str]) -> str:
    w = sorted(craft_guards.stem_word_count(s) for s in stems)
    multi = sum(1 for s in stems if craft_guards.explanation_sentence_count(s) > 1)
    return (f"n={len(w)} median={statistics.median(w)} p90={w[int(0.9 * len(w))]} "
            f"max={max(w)} two_plus_sentences={multi} ({100 * multi // len(w)} %)")


rows = [q for i in range(1, 16) for q in json.loads((RUN / f"t{i}.json").read_text())]
out, dropped = [], {}
for q in rows:
    id8 = q["id"][:8]
    if id8 in DROP:
        dropped[q["id"]] = DROP[id8]
        continue
    q.update(FIX.get(id8, {}))
    if id8 in EXPLANATION_FIX:
        old, new = EXPLANATION_FIX[id8]
        assert old in q["explanation"], id8
        q["explanation"] = q["explanation"].replace(old, new)
    assert q["language"] == "uk" and q.get("source_url"), id8
    assert craft_guards.plain_stem_reason(q["question"]) is None, id8
    out.append(q)
assert set(DROP) | set(FIX) <= {q["id"][:8] for q in rows}, "a review id matches no row"

(RUN / "merged-uk.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
(RUN / "dropped.json").write_text(json.dumps(dropped, ensure_ascii=False, indent=1))
mcq = sum(1 for q in out if q.get("possible_answers"))
print(f"kept {len(out)} of {len(rows)}; dropped {len(dropped)}; fixed {len(FIX)}; mcq {mcq}")
print("pilot   ", stats([q["question"] for q in out]))
print("baseline", stats([q["question"] for q in json.loads(BASELINE.read_text())]))
