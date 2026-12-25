"""READ-ONLY: English kids questions in prod per topic and status, plus the gates-v2 hold reasons of this batch."""
import asyncio
import json
import os
from collections import Counter


async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    await c.execute("set default_transaction_read_only=on")
    for r in await c.fetch("select age_band, category, review_status, count(*) n from questions where language='en' "
                           "and age_band is not null group by 1,2,3 order by 1,2,3"):
        print(r["age_band"], r["category"], r["review_status"], r["n"])
    rows = await c.fetch("select id, question, category, review_status, provenance from questions "
                         "where language='en' and age_band is not null and review_status <> 'approved'")
    out = []
    for r in rows:
        gm = r["provenance"]
        gm = json.loads(gm) if isinstance(gm, str) else (gm or {})
        ex = gm.get("extra") or {}
        out.append({"id": str(r["id"]), "pilot_id": ex.get("pilot_id"), "category": r["category"], "question": r["question"],
                    "status": r["review_status"], "gates": ex.get("gates_v2") or ex.get("review_block_reason") or
                    {k: v for k, v in ex.items() if "gate" in k or "block" in k or "reason" in k}})
    print(json.dumps(out, ensure_ascii=False, indent=1))
asyncio.run(main())
