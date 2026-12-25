"""READ-ONLY: rows per language, category and review status for extra-* categories and today's tag."""
import os, asyncio
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    await c.execute("set default_transaction_read_only=on")
    rows = await c.fetch("select language, category, review_status, count(*) n from questions where category like 'extra-%' group by 1,2,3 order by 1,2,3")
    agg = {}
    for r in rows:
        agg.setdefault((r["language"], r["category"]), {})[r["review_status"]] = r["n"]
    for (l, cat), d in agg.items():
        print(l, cat, d)
asyncio.run(main())
