"""Merge the reviewed top-up batches into one import file.
Keeps ids from review-<cat>.json, applies its fixes, sets the category explicitly
(the importer keeps it), tags the rows and writes merged-en.json + ids.txt.
Same shape as docs/testing/runs/seasonal-2026-11-19/merge.py.
Usage: python3 merge.py sports food-everyday"""

import json
import sys
from pathlib import Path

RUN = Path(__file__).parent
TAGS = ["stock-topup", "stock-topup-2026-12"]

out, counts = [], {}
for cat in sys.argv[1:]:
    review = json.loads((RUN / f"review-{cat}.json").read_text())
    keep = set(review["keep"])
    other = set(review.get("other_category", []))
    assert other <= keep, f"{cat}: other_category ids must be kept"
    fixes = {}
    for f in review.get("fix", []):
        fixes.setdefault(f["id"], {})[f["field"]] = f["new"]
    assert set(fixes) <= keep, f"{cat}: a fix for a row that is not kept"
    rows = []
    for p in sorted((RUN / "gen").glob(f"{cat}-*.json")):
        if p.name.endswith(".usage.json"):
            continue
        for q in json.loads(p.read_text()):
            if q["id"] not in keep:
                continue
            q.update(fixes.get(q["id"], {}))
            assert q["language"] == "en" and q.get("source_url"), q["id"]
            if q["id"] not in other:  # reviewer: fits the target category
                q["category"] = cat
            q["tags"] = sorted(set(q.get("tags") or []) | set(TAGS))
            rows.append(q)
    assert len(rows) == len(keep), f"{cat}: {len(keep) - len(rows)} kept ids not found"
    counts[cat] = len(rows)
    out += rows
(RUN / "merged-en.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
(RUN / "ids.txt").write_text("\n".join(q["id"] for q in out) + "\n")
print(counts, "->", len(out), "rows in merged-en.json")
