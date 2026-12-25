"""Merge the reviewed wave-2 cells (#242) into approved-<category>-<lang>.json.
Reads gen/<cat>-<lang>-*.json and reviews/<cat>-<lang>[-tN].json ({"keep","drop","fix"} from review.py, which already
folds in pass 2 = web check against the source + spoiler check). Applies fixes and EXTRA_FIXES, sets the category
explicitly, tags extra-2026-12, writes the approved files and prints counts, MCQ share and drop totals.
Usage: python3 merge.py"""
import json
from collections import Counter
from pathlib import Path

RUN = Path(__file__).parent
CELLS = {c: "uk" for c in ("extra-christmas", "extra-video-games", "extra-superheroes", "extra-harry-potter", "extra-dune", "extra-hunger-games", "extra-techno")}
TAGS = ["extra-2026-12", "uk-extra-2026-12-15"]
FIELDS = {"question", "correct_answer", "alternative_answers", "possible_answers", "explanation", "source_url", "source_excerpt"}
# Session fixes on top of the reviewers' files (id prefix -> fields); also DROP for rows removed by the driver's own checks.
EXTRA_FIXES: dict = {}
DROP: dict = {}  # id prefix -> reason
drops_all = Counter()
for cat, langs in CELLS.items():
    for lang in langs.split():
        rps = sorted((RUN / "reviews").glob(f"{cat}-{lang}.json")) + sorted((RUN / "reviews").glob(f"{cat}-{lang}-t*[0-9].json"))
        rps = [p for p in rps if ".pass1" not in p.name]
        if not rps:
            print(f"{cat} {lang}: NO REVIEW"); continue
        keep, fixes = set(), {}
        for rp in rps:
            r = json.loads(rp.read_text())
            keep |= set(r["keep"])
            drops_all.update(d["why"] for d in r["drop"])
            for f in r.get("fix", []):
                if f["field"] in FIELDS:
                    fixes.setdefault(f["id"], {})[f["field"]] = f["new"]
        out, seen, bad = [], set(), []
        oc = RUN / "reviews" / f"offcat-{lang}.json"
        unfit = {r["id"] for r in json.loads(oc.read_text()) if not r["fit"]} if cat == "extra-fairy-tales" and oc.exists() else set()
        for p in sorted(RUN.glob(f"gen/{cat}-{lang}-*.json")):
            if p.name.endswith("usage.json"):
                continue
            for q in json.loads(p.read_text()):
                if q["id"] not in keep or q["id"] in seen:
                    continue
                if q["id"] in unfit:
                    seen.add(q["id"]); drops_all["off_category_final"] += 1; continue
                if q["id"][:8] in DROP:
                    drops_all["driver_" + DROP[q["id"][:8]]] += 1; continue
                seen.add(q["id"])
                q.update(fixes.get(q["id"], {}))
                q.update(EXTRA_FIXES.get(q["id"][:8], {}))
                assert q["language"] == lang and q.get("source_url"), q["id"]
                if q.get("possible_answers"):
                    opts = list(q["possible_answers"].values()) if isinstance(q["possible_answers"], dict) else q["possible_answers"]
                    if q["correct_answer"] not in opts:
                        bad.append(q["id"][:8])
                q["category"] = cat
                q["tags"] = sorted(set(q.get("tags") or []) | set(TAGS))
                out.append(q)
        (RUN / f"approved-{cat}-{lang}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
        mcq = sum(1 for q in out if q.get("possible_answers"))
        print(f"{cat} {lang}: {len(out)}  mcq {mcq} ({100 * mcq // max(len(out), 1)}%)" + (f"  MCQ answer not an option: {bad}" if bad else ""))
print("drops:", dict(drops_all))
