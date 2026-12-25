"""READ-ONLY: Czech kids questions in prod -> live-cs-kids.json; prints kids counts per language/category/status.
Usage: dump_live.py [out-name]   (default live-cs-kids.json)"""
import asyncio
import json
import os
import sys
from collections import Counter
from pathlib import Path


async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    await c.execute("set default_transaction_read_only=on")
    rows = await c.fetch("select id, question, correct_answer, possible_answers, age_band, category, review_status "
                         "from questions where language='cs' and age_band is not null order by age_band, category")
    out = [dict(r) for r in rows]
    for o in out:
        o["id"] = str(o["id"])
        for k in ("possible_answers", "correct_answer"):  # jsonb columns arrive as JSON text
            if isinstance(o[k], str):
                try:
                    o[k] = json.loads(o[k])
                except ValueError:
                    pass
    name = sys.argv[1] if len(sys.argv) > 1 else "live-cs-kids.json"
    Path(__file__).with_name(name).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    agg = await c.fetch("select language, category, review_status, count(*) n from questions "
                        "where age_band is not null group by 1,2,3 order by 1,2,3")
    print("cs kids rows:", len(out), Counter((o["category"], o["review_status"]) for o in out))
    for r in agg:
        print(r["language"], r["category"], r["review_status"], r["n"])
asyncio.run(main())
