"""Rows removed by the driver after reading all approved files (after twins.py)."""
import glob, json
DROP = {"fc1c647a": "clumsy condition in the sentence", "55236a84": "third Tamagotchi question in cs", "7dbdf994": "third Tamagotchi question in cs, off category",
        "d5eb4d2e": "Hawaiian shirt => United States, disputable", "8995b64d": "answer changes with the monarch"}
hit = set()
for f in glob.glob("approved-fun8-*.json"):
    d = json.load(open(f)); k = [q for q in d if q["id"][:8] not in DROP]; hit |= {q["id"][:8] for q in d} - {q["id"][:8] for q in k}
    if len(k) < len(d): json.dump(k, open(f, "w"), ensure_ascii=False, indent=1)
print("dropped", len(hit), "of", len(DROP))
