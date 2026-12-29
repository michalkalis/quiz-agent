"""Final state per question -> not-written.json and counts."""
import glob, json
from collections import Counter
from pathlib import Path
run = Path(__file__).parent; last = {}
for f in ["batch.json", "parents.json", *sorted(p.name for p in run.glob("shard-[abcx]*.json")), *sorted(p.name for p in run.glob("shard-r*.json"))]:
    for i in json.load(open(run / f))["items"]:
        if last.get(i["id"], {}).get("apply") != "approved": last[i["id"]] = i
ok = [i for i in last.values() if i.get("apply") == "approved"]; no = [i for i in last.values() if i.get("apply") != "approved"]
def why(i):
    if not i.get("apply"): return "wording failed its check"
    if i["apply"] != "gate_hold": return i["apply"]
    f = " ".join(((i.get("gate_record") or {}).get("fact_check") or {}).get("findings") or [])
    r = i["gate_reason"].replace("gates_v2=", "")
    return r + (" contradicted" if "contradicted" in f else "") if "fail" in r else r
print("rewritten", len(ok), Counter(i["lang"] for i in ok), "\nold text", len(no), Counter(i["lang"] for i in no), Counter(why(i) for i in no))
json.dump([{"id": i["id"], "lang": i["lang"], "live_question": i["question"], "proposed": (i.get("rewrite") or {}).get("question"), "answer": i["correct_answer"], "live_explanation": i["explanation"], "why": why(i), "findings": [*(((i.get("gate_record") or {}).get("language") or {}).get("findings") or []), *(((i.get("gate_record") or {}).get("fact_check") or {}).get("findings") or [])]} for i in no], open(run / "not-written.json", "w"), ensure_ascii=False, indent=1)
c = [i for i in no if "contradicted" in why(i)]
for i in c[:25]: print("-", i["question"][:160], "|", i["correct_answer"], "|", str(i["gate_record"]["fact_check"]["findings"])[:260])
w = sorted(len(i["question"].split()) for i in ok); v = sorted(len(i["rewrite"]["question"].split()) for i in ok); print("median words", w[len(w)//2], v[len(v)//2])
