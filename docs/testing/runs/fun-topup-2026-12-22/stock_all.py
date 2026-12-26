"""READ-ONLY: approved / pending rows per language and category (core, family, extra), and the window of extra categories."""
import os, asyncio, collections
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False); await c.execute("set default_transaction_read_only=on")
    t = collections.defaultdict(dict)
    for r in await c.fetch("select language l, category k, count(*) filter (where review_status='approved') a, count(*) filter (where review_status='approved' and difficulty='easy') e, count(*) filter (where review_status='pending_review') p from questions where pack_id is null group by 1,2"):
        t[r["k"]][r["l"]] = f"{r['a']}/{r['e']}/{r['p']}"
    L = sorted({l for v in t.values() for l in v}); print("approved/easy/pending".ljust(26), *[x.ljust(13) for x in L])
    for k in sorted(t, key=str): print(str(k).ljust(26), *[t[k].get(x, "-").ljust(13) for x in L])
asyncio.run(main())
