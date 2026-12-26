"""fix/texts.py + the read rows -> fix/fixes.json (id, field, old, new) and fix/fixed-rows.json for langcheck."""
import json, sys
from pathlib import Path
run = Path(__file__).parent; sys.path.insert(0, str(run / "fix"))
import texts
d = json.loads((run / "fix/items.json").read_text())
after = {r["id"]: r["explanation"] for r in json.loads((run / "fix/lang89.json").read_text())}
out, rows = [], []
def group(name, src, fixes, every=False):
    seen = set()
    for r in src:
        f = fixes.get(r["id"][:8], {})
        if not f and not every: continue
        seen.add(r["id"][:8]); new = {}
        if name == "language": new["explanation"] = after[r["id"]]
        if "q" in f: new["question"] = f["q"]
        if "e" in f: new["explanation"] = f["e"]
        opts, ans = dict(r["possible_answers"] or {}), r["correct_answer"]
        if "a" in f: new["correct_answer"] = f["a"]
        if "o" in f:
            assert set(f["o"]) <= set(opts), r["id"]
            newo = {**opts, **f["o"]}; new["possible_answers"] = newo
            if ans not in opts:  # answer stored as the option text
                key = [k for k, v in opts.items() if v == ans]
                assert len(key) == 1, (r["id"], ans, opts)
                new["correct_answer"] = newo[key[0]]
        if "alt" in f: new["alternative_answers"] = list(dict.fromkeys((r["alternative_answers"] or []) + f["alt"]))
        new = {k: v for k, v in new.items() if v != r[k]}
        out.extend({"group": name, "id": r["id"], "lang": r["lang"], "field": k, "old": r[k], "new": v} for k, v in new.items())
        rows.append({**r, **new, "group": name})
    assert seen >= set(fixes), set(fixes) - seen
group("language", d["language"], texts.ADULT, every=True)
group("kids", d["kids"], texts.KIDS)
group("options", d["options"], texts.OPTIONS)
long = [(r["id"][:8], v) for r in rows if r["group"] == "options" for v in r["possible_answers"].values() if len(v) > 40]
print("rows", len(rows), "field changes", len(out), "options still over 40:", long)
nochange = [r["id"][:8] for r in rows if not any(o["id"] == r["id"] for o in out)]
print("rows without a change:", nochange)
(run / "fix/fixes.json").write_text(json.dumps({"fixes": out}, ensure_ascii=False, indent=1))
(run / "fix/fixed-rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
