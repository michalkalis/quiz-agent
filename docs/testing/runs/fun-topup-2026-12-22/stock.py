"""READ-ONLY: approved questions (what App Store players get) per language, category and difficulty."""
import os, asyncio, collections
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False); await c.execute("set default_transaction_read_only=on")
    rows = await c.fetch("select language l, category cat, difficulty d, count(*) n from questions where review_status='approved' group by 1,2,3")
    t = collections.defaultdict(collections.Counter)
    for r in rows: t[(r["cat"] or "-", r["l"])][r["d"]] += r["n"]
    cats = sorted({k[0] for k in t})
    print(f"{'category':34}" + "".join(f"{l:>20}" for l in ["en", "sk", "cs", "uk"]) + "   total(easy/medium/hard)")
    for cat in cats:
        print(f"{cat[:33]:34}" + "".join(f"{sum(t[(cat,l)].values()):>7} {t[(cat,l)]['easy']:>3}/{t[(cat,l)]['medium']:>3}/{t[(cat,l)]['hard']:>3}" + " " for l in ["en","sk","cs","uk"]))
    for r in await c.fetch("select column_name from information_schema.columns where table_name='questions' order by ordinal_position"): print(r[0], end=" ")
    print(); print([r[0] for r in await c.fetch("select table_name from information_schema.tables where table_schema='public'")])
asyncio.run(main())
