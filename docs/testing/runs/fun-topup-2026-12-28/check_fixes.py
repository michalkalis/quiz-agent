"""READ-ONLY: which fixes of critic/fixes.json are in the database, and the status of their questions. Usage: ro.sh check_fixes.py"""
import os, asyncio, json
RUN = os.path.dirname(os.path.abspath(__file__))
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False); await c.execute("set default_transaction_read_only=on")
    n = 0
    for f in json.load(open(f"{RUN}/critic/fixes.json"))["fixes"]:
        r = await c.fetchrow(f"select review_status, {f['field']} v, embedding is not null e from questions where id::text=$1", f["id"]); v = r["v"]
        if f["field"] in ("possible_answers", "correct_answer", "alternative_answers", "headline_answer") and isinstance(v, str) and v[:1] in '"[{': v = json.loads(v)
        ok = v == f["new"]; n += ok
        if not ok or r["review_status"] != "approved": print(f["id"][:8], f["field"], "in place" if ok else "OLD" if v == f["old"] else "OTHER", r["review_status"], r["e"])
    print("in place", n)
asyncio.run(main())
