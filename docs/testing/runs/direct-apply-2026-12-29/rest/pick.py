"""Decorated in the audit, but the text changed before the worklist was built: read the current text again. pick.py <db url>"""
import asyncio, json, re, sys, asyncpg
from pathlib import Path
R = Path(__file__).parent; N = R.parent
have = {i["id"] for f in ("batch", "parents") for i in json.load(open(N / f"{f}.json"))["items"]}
ids = [k for k, v in json.load(open(N / "scan.json")).items() if v["v"] == "decorated" and k not in have]
async def m():
    c = await asyncpg.connect(re.sub(r"^postgresql\+\w+", "postgresql", sys.argv[1]))
    r = await c.fetch("select to_jsonb(q)-'embedding'-'embedding_qa'-'provenance' j from questions q where id=any($1::uuid[]) and review_status='approved' and type<>'audio' and pack_id is null", ids); await c.close()
    json.dump([json.loads(x[0]) for x in r], open(R / "in.json", "w"), ensure_ascii=False); print(len(ids), len(r))
asyncio.run(m())
