"""Take verified items of batch.json that no shard has yet and put them into new shards: split.py <wave> <shards>"""
import glob, json, sys
from pathlib import Path
run = Path(__file__).parent; wave, k = sys.argv[1], int(sys.argv[2])
d = json.load(open(run / "batch.json"))
have = {i["id"] for f in glob.glob(str(run / "shard-*.json")) for i in json.load(open(f))["items"]}
todo = [i for i in d["items"] if i["state"] == "verified" and i["id"] not in have]
for n in range(k): (run / f"shard-{wave}{n}.json").write_text(json.dumps({**d, "items": todo[n::k]}, ensure_ascii=False, indent=1))
print(wave, len(todo))
