"""READ-ONLY: rows of this run in prod by language and status (must equal the import logs: 557 rows, 509 approved)."""
import os, asyncio
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False); await c.execute("set default_transaction_read_only=on")
    rows = await c.fetch("select language, review_status, count(*) n, count(embedding) e from questions where tags::text like '%fun-topup-2026-12-22%' or tags::text like '%kids-topics-2026-12-22%' group by 1,2 order by 1,2")
    for r in rows: print(tuple(r))
    print("total", sum(r["n"] for r in rows), "approved", sum(r["n"] for r in rows if r["review_status"] == "approved"), "with embedding", sum(r["e"] for r in rows))
asyncio.run(main())
