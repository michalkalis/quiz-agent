"""READ-ONLY: where the 505 uk rows prepared on 2026-12-13 are in production (all are imported already), by status and review time."""
import os, asyncio, json
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False); await c.execute("set default_transaction_read_only=on")
    ids = [q["id"] for q in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../uk-plain-500-2026-12-13/merged-uk.json")))]
    for r in await c.fetch("select review_status s, reviewed_at::date d, reviewed_by b, count(*) n from questions where id::text = any($1) group by 1,2,3 order by 4 desc", ids): print(tuple(r))
asyncio.run(main())
