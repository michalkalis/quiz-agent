import asyncio,re,sys,json,asyncpg
from collections import Counter
async def main():
    c=await asyncpg.connect(re.sub(r"^postgresql\+\w+","postgresql",sys.argv[1]))
    async with c.transaction(readonly=True):
        cols=[r[0] for r in await c.fetch("select column_name from information_schema.columns where table_name='questions'")]; print(cols)
        rows=await c.fetch("select to_jsonb(q)-'embedding'-'embedding_qa'-'provenance' j from questions q where (review_status='approved' or type='audio') and pack_id is null")
    rows=[json.loads(r[0]) for r in rows]; json.dump(rows,open(sys.argv[2],'w'),ensure_ascii=False)
    for k in ('type','language','age_band'):
        print(k,Counter(str(r.get(k)) for r in rows))
asyncio.run(main())
