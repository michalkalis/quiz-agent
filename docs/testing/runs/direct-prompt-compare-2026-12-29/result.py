"""Open the key and compare the arms."""
import collections, json, os, statistics as st
RUN = os.path.dirname(os.path.abspath(__file__)); L = lambda f: json.load(open(f"{RUN}/{f}"))
arm, rows, scan = L("arm-map.json"), {r["id"]: r for r in L("check-input.json")}, L("scan.json")
judge = {k: v for s in ("sk", "en", "kids") for k, v in L(f"judge-{s}.json").items()}
fact = {r["id"]: r["verdict"] for r in map(json.loads, open(RUN + "/check-results.jsonl"))}
for s in ("sk", "en", "kids", None):
    for a in ("old", "new"):
        ids = [i for i, m in arm.items() if m["arm"] == a and s in (None, m["set"])]
        C = collections.Counter
        print(s or "ALL", a, len(ids), "| words", round(st.mean(len(rows[i]["question"].split()) for i in ids), 1),
              "|", dict(C(scan[i]["v"] for i in ids if i in scan)), "|", dict(C(judge[i][0] for i in ids if i in judge)),
              dict(C(judge[i][1] for i in ids if i in judge and judge[i][1])), "|", dict(C(fact.get(i, "missing") for i in ids)),
              "|", dict(C(rows[i]["difficulty"] for i in ids)))
