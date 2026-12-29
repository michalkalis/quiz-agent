"""Read-only: every written text is live, under an approval of exactly that text, with a vector; held ones kept the old text."""
import asyncio, glob, json, re, sys
from collections import Counter
from pathlib import Path
import asyncpg
run = Path(__file__).parent
want, keep = {}, {}
seen = {}
for l in open(run / "fix/applied.jsonl"): i = json.loads(l); seen[i["id"]] = i
for i in seen.values():
    (want if i["state"] == "approved" else keep)[i["id"]] = i["new"] if i["state"] == "approved" else i["old"]
for f in [*glob.glob(str(run / "shard-*.json")), str(run / "parents.json")]:
    for i in json.load(open(f))["items"]:
        if i.get("apply") == "approved": want[i["id"]] = {"question": i["rewrite"]["question"], "explanation": i["rewrite"]["explanation"]}
        elif i.get("apply") == "gate_hold": keep[i["id"]] = {"question": i["question"]}
for i in want: keep.pop(i, None)
async def main():
    c = await asyncpg.connect(re.sub(r"^postgresql\+\w+", "postgresql", sys.argv[1]))
    for t in ("json", "jsonb"): await c.set_type_codec(t, encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
    rows = {str(r["id"]): r for r in await c.fetch("select *, embedding is not null v, question_approval_fingerprint(coalesce(reviewed_by,''),question,possible_answers,correct_answer,headline_answer,explanation) fp from questions where id=any($1::uuid[])", [*want, *keep])}
    n = Counter()
    for i, t in want.items():
        r = rows[i]; n["written"] += 1
        n["written wrong"] += not (r["review_status"] == "approved" and r["fp"] == r["approval_fingerprint"] and r["v"] and all((r[k] or "") == (v or "") for k, v in t.items()))
    for i, t in keep.items(): n["held"] += 1; n["held changed"] += any(rows[i][k] != v for k, v in t.items())
    print(dict(n), dict(await c.fetch("select coalesce(language,'en'), count(*) from questions where review_status='approved' and pack_id is null group by 1")))
    print("stale translations", await c.fetchval("select count(*) from question_translations where status='stale'"))
    await c.close()
asyncio.run(main())
