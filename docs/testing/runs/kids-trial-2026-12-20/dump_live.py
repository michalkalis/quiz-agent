"""READ-ONLY: Slovak kids questions in prod -> live-sk-kids.json (question, answer, options, band, category, status)."""
import asyncio, json, os
from pathlib import Path
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    await c.execute("set default_transaction_read_only=on")
    rows = await c.fetch("select * from questions where language='sk' and age_band is not null order by age_band, category")
    out = [{k: (r[k] if k in r.keys() else None) for k in ("id", "question", "correct_answer", "possible_answers", "age_band", "category", "review_status")} for r in rows]
    for o in out:
        o["id"] = str(o["id"])
        for k in ("possible_answers", "correct_answer"):  # jsonb columns arrive as JSON text
            if isinstance(o[k], str):
                try:
                    o[k] = json.loads(o[k])
                except ValueError:
                    pass
    Path(__file__).with_name("live-sk-kids.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    from collections import Counter
    print(len(out), Counter((o["age_band"], o["category"], o["review_status"]) for o in out))
asyncio.run(main())
