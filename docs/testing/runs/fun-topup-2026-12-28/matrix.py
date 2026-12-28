"""Stock by fun verdict: per language and core category: total, weak, fun (good), fun and easy. Input: judge/."""
import json, collections
from pathlib import Path
R = Path(__file__).parent / "judge"
for l in ("en", "sk", "cs", "uk"):
    rows = json.loads((R / f"input-{l}.json").read_text()); v = json.loads((R / f"verdict-{l}.json").read_text())
    t = collections.defaultdict(collections.Counter)
    for r in rows:
        if r["category"].startswith(("extra-", "family-")): continue
        x = v.get(r["id"], ["none", ""])[0]; c = t[r["category"]]
        c["n"] += 1; c[x] += 1; c[f"{x}_{r['difficulty']}"] += 1; c["own"] += not r.get("tr")
    print(l, "category: all | weak | good | good easy/medium/hard")
    for k, c in sorted(t.items(), key=lambda kv: kv[1]["good"]):
        print(f"   {k:18}{c['n']:4} |{c['weak']:4} |{c['good']:4} | {c['good_easy']}/{c['good_medium']}/{c['good_hard']}")
