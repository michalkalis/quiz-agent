"""gen/<cell>-<lang>.json + judge/<cell>-<lang>.json -> questions-<lang>.json in the import format. Only rows the judge called good; rows over the
kids length caps, with a broken option set, a repeated answer in the cell or a wrong source are left out and reported.
Usage: merge.py <lang> [cell filter ...]"""
import json, os, sys, uuid
from collections import Counter
from pathlib import Path
from quiz_shared.models.question import Question
from app.kids_check import length_violation
from topics import CELLS, NATIVE, UK_ONLY, NAME_IN, cell_id
RUN = Path(__file__).parent; lang, flt = sys.argv[1], sys.argv[2:]; ROUND = os.environ.get("ROUND", ""); FLOW = "kids-topics-2026-12-22"
LIVE = json.loads((RUN / "live-kids.json").read_text())
YES = {"yes", "no", "áno", "nie", "ano", "ne", "так", "ні"}
DROP = json.loads((RUN / "judge/driver-drop.json").read_text()) if (RUN / "judge/driver-drop.json").exists() else {}
out, why = [], Counter()
for band, cat, *_ in [c for c in CELLS + NATIVE + (UK_ONLY if lang == "uk" else []) if not flt or any(f in cell_id(c[0], c[1]) for f in flt)]:
    cid = cell_id(band, cat) + ROUND; g = RUN / "gen" / f"{cid}-{lang}.json"; j = RUN / "judge" / f"{cid}-{lang}.json"
    if not (g.exists() and j.exists()): print("missing", cid, lang); continue
    v = json.loads(j.read_text()); seen = Counter()
    for r in LIVE:   # answers of this topic already live in the language, so a second round does not repeat them
        if r["category"] == cat and r["age_band"] == band and r["language"] == lang and r["review_status"] == "approved":
            po, x = json.loads(r["po"] or "null"), json.loads(r["a"]); seen[str(po.get(x, x) if isinstance(po, dict) else x).lower()] += 1
    for q in json.loads(g.read_text()):
        pid = f"{cid}-{q['n']:02d}"
        if v.get(pid, [""])[0] != "good": why[f"judge {v.get(pid, ['none'])[0]}"] += 1; continue
        if f"{pid}-{lang}" in DROP: why["driver"] += 1; continue
        opts = [o.strip() for o in q["options"]]; ans = q["correct_answer"].strip()
        if opts and (ans not in opts or len(set(opts)) != len(opts) or not 2 <= len(opts) <= 4): why["options"] += 1; print("options", pid, opts, ans); continue
        if ans.lower() not in YES and seen[ans.lower()]: why["same answer"] += 1; continue
        letters = dict(zip("abcd", opts)) if opts else None
        row = {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"trubbo/{FLOW}/{pid}-{lang}")), "question": q["question"].strip(), "topic": NAME_IN[cat][lang], "category": cat, "difficulty": q["difficulty"],
               "language": lang, "age_band": band, "age_appropriate": "all", "explanation": q["explanation"].strip(), "source": "generated", "source_url": q["source_url"], "source_excerpt": q["source_excerpt"],
               "tags": ["family", FLOW, pid], "generation_metadata": {"model": "claude-opus-5-6 (subscription session)", "pipeline": "kids", "generation_flow": FLOW, "extra": {"pilot_id": pid, "shape": q["shape"]}},
               "type": "text_multichoice" if opts else "text", "possible_answers": letters, "correct_answer": next(k for k, o in letters.items() if o == ans) if opts else ans, "alternative_answers": q["alternative_answers"] if not opts else []}
        try: bad = length_violation(Question.model_validate(row), band)
        except Exception as e: bad = f"model {str(e)[:120]}"
        if not q["source_url"].startswith("http") or not q["source_excerpt"].strip(): bad = "no source"
        if bad: why["length/model"] += 1; print("out", pid, bad); continue
        seen[ans.lower()] += 1; out.append(row)
Path(RUN / f"questions{ROUND}-{lang}{'-' + flt[0] if flt else ''}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
print(lang, len(out), dict(Counter(f"{r['age_band'][5:]}-{r['category'][7:]}" for r in out)), "left out", dict(why), "difficulty", dict(Counter(r["difficulty"] for r in out)))
