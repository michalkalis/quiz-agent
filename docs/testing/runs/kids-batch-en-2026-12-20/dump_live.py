"""READ-ONLY: every kids question in prod (any language, any status) -> live-kids.json for the duplicate check,
plus the en/GB-vs-US spelling habit of the existing English corpus (printed only)."""
import asyncio
import json
import os
from collections import Counter
from pathlib import Path


async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    await c.execute("set default_transaction_read_only=on")
    rows = await c.fetch("select id, question, correct_answer, possible_answers, language, age_band, category, review_status"
                         " from questions where age_band is not null order by language, age_band, category")
    out = []
    for r in rows:
        o = dict(r)
        o["id"] = str(o["id"])
        for k in ("possible_answers", "correct_answer"):  # jsonb columns arrive as JSON text
            if isinstance(o[k], str):
                try:
                    o[k] = json.loads(o[k])
                except ValueError:
                    pass
        out.append(o)
    Path(__file__).with_name("live-kids.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(len(out), sorted(Counter((o["language"], o["category"], o["review_status"]) for o in out).items()))
    for gb, us in (("colour", "color"), ("favourite", "favorite"), ("grey", "gray"), ("mum", "mom"), ("centre", "center")):
        n = await c.fetchval("select count(*) filter (where question ~* $1), count(*) filter (where question ~* $2) "
                             "from questions where language='en'", rf"\m{gb}", rf"\m{us}")
        print(gb, us, await c.fetchrow("select count(*) filter (where question||' '||coalesce(explanation,'') ~* $1) gb,"
                                       " count(*) filter (where question||' '||coalesce(explanation,'') ~* $2) us"
                                       " from questions where language='en'", rf"\m{gb}", rf"\m{us}"))
asyncio.run(main())
