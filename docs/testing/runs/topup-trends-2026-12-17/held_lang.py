"""READ-ONLY: language-held rows of wave fun1 with the finding and the full explanation."""
import os, asyncio, json
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    await c.execute("set default_transaction_read_only=on")
    ids = [q["id"] for q in json.load(open(os.path.dirname(__file__) + "/fun1-all.json"))]
    rows = await c.fetch("select id::text, question, correct_answer, explanation, (provenance->'extra'->'gates_v2')::text g from questions where id::text = any($1) and review_status='pending_review'", ids)
    for r in rows:
        g = json.loads(r["g"] or "{}")
        if g.get("reasons") != ["language_fail"]: continue
        print(r["id"], "|", r["question"], "->", r["correct_answer"], "\n  F:", g["language"]["findings"], "\n  E:", r["explanation"])
asyncio.run(main())
