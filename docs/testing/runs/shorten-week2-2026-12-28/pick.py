"""Weekly batch: longest live texts first. Left out: texts already held (they failed in
December and wait for a person) and English questions with a stored translation
(a new English text makes the approved sk/cs translation stale)."""
import json, sys
from collections import Counter
from pathlib import Path
run = Path(__file__).parent; n = int(sys.argv[1])
d = json.loads((run / "all.json").read_text())
parents = {i["question_id"] for i in d["items"] if i["state"] == "after_parent"}
live = [i for i in d["items"] if not i["held"] and i["state"] == "planned"]
tried = {i["id"] for f in run.parent.glob("shorten-week1-*/shard-*.json") for i in json.loads(f.read_text())["items"]}
free = [i for i in live if i["kind"] == "question" and not (i["kind"] == "question" and i["id"] in parents) and i["id"] not in tried]
print("live", len(live), "| with stored translation or tried in batch 1", len(live) - len(free))
print("live words", sorted(Counter(i["words"] for i in live).items(), reverse=True))
pick = sorted(free, key=lambda i: (-i["words"], i["key"]))[:n]
print("picked", Counter((i["kind"], i["lang"]) for i in pick), "words", pick[0]["words"], "to", pick[-1]["words"])
(run / "batch.json").write_text(json.dumps({"meta": d["meta"], "items": pick}, ensure_ascii=False, indent=1, default=str))
