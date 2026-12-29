"""Mix both arms, drop the labels, keep the key in arm-map.json."""
import collections, glob, json, os, random
RUN = os.path.dirname(os.path.abspath(__file__)); random.seed(29)
AGES = {"kids_4_6": "4-6", "kids_7_9": "7-9", "kids_10_12": "10-12"}
themes = json.load(open(RUN + "/themes.json")); rows, arm, c = [], {}, collections.Counter()
for f in sorted(glob.glob(RUN + "/gen/*.json")):
    if f.endswith("usage.json"): continue
    a, s, i = os.path.basename(f)[:-5].split("-"); t = themes[s][int(i) - 1]
    for q in json.load(open(f)):
        arm[q["id"]] = {"arm": a, "set": s, "theme": int(i)}; c[a, s] += 1
        rows.append({**q, "set": s, "ages": AGES.get(t.get("audience"))})
random.shuffle(rows)
open(RUN + "/check-input.jsonl", "w").write("".join(json.dumps(q, ensure_ascii=False, default=str) + "\n" for q in rows))
json.dump(rows, open(RUN + "/check-input.json", "w"), ensure_ascii=False, default=str)
json.dump(arm, open(RUN + "/arm-map.json", "w")); print(len(rows), dict(c))
