"""Rows of fun10-uk removed by the driver after reading all approved files (after twins.py)."""
import glob
import json
DROP = {"af68d8d6": "Crimea, too close to the war", "9380278a": "Belarus border, too close to the war", "086e68c3": "country in a current war",
        "c6007bcb": "film title left in English", "efbbbc89": "fairy tale under sports"}
hit = set()
for f in glob.glob("approved-fun10-uk_*.json"):
    d = json.load(open(f))
    k = [q for q in d if q["id"][:8] not in DROP]
    hit |= {q["id"][:8] for q in d} - {q["id"][:8] for q in k}
    if len(k) < len(d):
        json.dump(k, open(f, "w"), ensure_ascii=False, indent=1)
print("dropped", len(hit), "of", len(DROP))
