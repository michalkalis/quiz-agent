"""READ-ONLY: sk and cs rows of this run that are not approved in production."""
import os, asyncio
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False); await c.execute("set default_transaction_read_only=on")
    for l in ("sk", "cs"):
        r = await c.fetch("select left(id::text,8) i, review_status s from questions where language=$1 and tags::text like '%fun-topup-2026-12-28%' and review_status<>'approved' order by 1", l)
        print(l, len(r), {x["s"] for x in r}, " ".join(x["i"] for x in r))
asyncio.run(main())
