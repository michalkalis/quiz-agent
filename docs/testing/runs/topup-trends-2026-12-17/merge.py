"""Merge one reviewed and rated wave into approved-<wave>_<category>.json (one file per category).
Reads gen/<wave>-*.json, reviews/<wave>_<cat>.json ({keep, drop, fix}) and verify/rate-<wave>.json (blind difficulty).
Applies the reviewers' fixes, sets the blind difficulty label, tags topup-2026-12-17 and the wave.
A kept row without a blind rating is left out and reported. Usage: merge.py <wave>"""
import glob
import json
import re
import sys
from collections import Counter
from pathlib import Path

RUN = Path(__file__).parent
wave = sys.argv[1]
FIELDS = {"question", "correct_answer", "alternative_answers", "possible_answers", "explanation", "source_url", "source_excerpt"}
DROP: dict = {"2a7c80af": "politics_film_svina"}  # id prefix -> reason, rows removed by the driver's own checks
rate = json.loads((RUN / "verify" / f"rate-{wave}.json").read_text())
keep, fixes, drops = set(), {}, Counter()
for rp in glob.glob(str(RUN / "reviews" / f"{wave}_*.json")):
    if rp.endswith(".pass1.json"):
        continue
    r = json.loads(Path(rp).read_text())
    keep |= set(r["keep"]); drops.update(d["why"] for d in r["drop"])
    for f in r.get("fix", []):
        if f["field"] in FIELDS:
            fixes.setdefault(f["id"], {})[f["field"]] = f["new"]
out, seen = {}, set()
for p in sorted(glob.glob(str(RUN / "gen" / f"{wave}-*.json"))):
    if not re.search(r"-\d+\.json$", p):
        continue
    for q in json.loads(Path(p).read_text()):
        if q["id"] not in keep or q["id"] in seen:
            continue
        seen.add(q["id"])
        if q["id"][:8] in DROP:
            drops["driver_" + DROP[q["id"][:8]]] += 1; continue
        if q["id"] not in rate:
            drops["no_rating"] += 1; continue
        q.update(fixes.get(q["id"], {}))
        if not q.get("source_url"):
            drops["no_source"] += 1; continue
        if q.get("possible_answers"):
            opts = list(q["possible_answers"].values()) if isinstance(q["possible_answers"], dict) else q["possible_answers"]
            if q["correct_answer"] not in opts:
                drops["mcq_answer_not_an_option"] += 1; continue
        q["difficulty"] = rate[q["id"]][1]
        q["tags"] = sorted(set(q.get("tags") or []) | {"topup-2026-12-17", wave})
        out.setdefault(q["category"], []).append(q)
for cat, rows in sorted(out.items()):
    (RUN / f"approved-{wave}_{cat}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    mcq = sum(1 for q in rows if q.get("possible_answers"))
    print(f"{wave} {cat}: {len(rows)}  mcq {100 * mcq // len(rows)}%  ", dict(Counter(q["difficulty"] for q in rows)))
print("drops:", dict(drops))
