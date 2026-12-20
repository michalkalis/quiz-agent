"""READ-ONLY: trial wave fun1 rows that stayed pending, with the gate's reason."""
import os, asyncio, json
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    await c.execute("set default_transaction_read_only=on")
    ids = [q["id"] for q in json.load(open(os.path.dirname(__file__) + "/fun1-all.json"))]
    rows = await c.fetch("select question, correct_answer, review_status, review_notes, (provenance->'extra'->'gates_v2')::text qr from questions where id::text = any($1)", ids)
    for r in rows:
        if r["review_status"] == "approved": continue
        g = json.loads(r["qr"] or "{}")
        fc = g.get("factcheck") or g.get("fact_check") or {}
        print("-", r["question"][:70], "->", r["correct_answer"], "\n   ", g.get("reasons"), "|", json.dumps({k: v for k, v in g.items() if k not in ("reasons",)}, ensure_ascii=False)[:520])
asyncio.run(main())
