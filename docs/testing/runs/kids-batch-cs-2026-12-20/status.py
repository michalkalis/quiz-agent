"""READ-ONLY: this run's rows in prod -> status.json (pilot id, band, topic, status, gate reasons, short findings)
and the cs kids count table. Run through dump_live.sh's environment: LIVE_DSN set, read-only transaction."""
import asyncio
import json
import os
from collections import Counter
from pathlib import Path


async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    await c.execute("set default_transaction_read_only=on")
    rows = await c.fetch("select question, category, age_band, review_status, reviewed_by, provenance from questions "
                         "where language='cs' and provenance->>'generation_flow' like 'kids-batch-cs-2026-12-20%'")
    out = []
    for r in rows:
        gm = r["provenance"]
        gm = json.loads(gm) if isinstance(gm, str) else gm
        ex = gm.get("extra") or {}
        g = ex.get("gates_v2") or {}
        out.append({"pilot_id": ex.get("pilot_id"), "category": r["category"], "status": r["review_status"],
                    "reviewed_by": r["reviewed_by"], "reasons": g.get("reasons"), "question": r["question"],
                    "language": (g.get("language") or {}).get("findings"),
                    "fact_check": {k: v for k, v in (g.get("fact_check") or {}).items() if k in ("verdict", "confidence", "findings", "reason")},
                    "repair": g.get("explanation_repair")})
    out.sort(key=lambda o: o["pilot_id"] or "")
    Path(__file__).with_name("status.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(Counter((o["category"], o["status"]) for o in out))
    agg = await c.fetch("select category, review_status, count(*) n from questions where language='cs' and age_band is not null group by 1,2 order by 1,2")
    for a in agg:
        print("cs", a["category"], a["review_status"], a["n"])
asyncio.run(main())
