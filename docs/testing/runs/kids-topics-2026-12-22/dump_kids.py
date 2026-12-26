"""READ-ONLY: every kids question in prod (any status, any language) -> live-kids.json; prints approved/pending per band, topic, language."""
import os, asyncio, json, collections
RUN = os.path.dirname(os.path.abspath(__file__))
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False); await c.execute("set default_transaction_read_only=on")
    rows = [dict(r) for r in await c.fetch("select id::text, language, age_band, category, review_status, difficulty, question, possible_answers::text po, correct_answer::text a, explanation, source_url, approval_revoked::text rev, tags::text from questions where category like 'family-%' order by category, language, id")]
    json.dump(rows, open(f"{RUN}/live-kids.json", "w"), ensure_ascii=False, indent=0)
    t = collections.Counter((r["age_band"], r["category"], r["language"], r["review_status"]) for r in rows)
    for k in sorted({x[:2] for x in t}, key=str): print(k, {l: f"{t[k+(l,'approved')]}/{t[k+(l,'pending_review')]}" for l in ("sk","cs","en","uk")})
asyncio.run(main())
