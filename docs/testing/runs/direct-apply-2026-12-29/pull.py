"""Take the questions whose facts the check contradicted out of play (founder's go-ahead 2026-12-29): approved -> pending_review,
findings kept in provenance. pull.py <db url> [--execute]. Undo: set review_status back to 'approved' where the record exists."""
import asyncio, json, re, sys
from pathlib import Path
import asyncpg
run = Path(__file__).parent
items = [i for i in json.loads((run / "not-written.json").read_text()) if "contradicted" in i["why"]]
assert len(items) == 33
async def main():
    c = await asyncpg.connect(re.sub(r"^postgresql\+\w+", "postgresql", sys.argv[1]))
    async with c.transaction():
        n = 0
        for i in items:
            rec = json.dumps({"reviewed_pull": {"findings": i["findings"], "actor": "claude-thread-2026-12-29", "run": run.name}})
            r = await c.execute("""update questions set review_status='pending_review',
              provenance = jsonb_set(coalesce(provenance,'{}'::jsonb), '{extra}', coalesce(provenance->'extra','{}'::jsonb) || $2::jsonb)
              where id=$1::uuid and review_status='approved'""", i["id"], rec)
            n += int(r.split()[-1])
        print("pulled", n, "of", len(items))
        assert n == len(items)
        if "--execute" not in sys.argv: raise SystemExit("dry run, rolled back")
    print("now", await c.fetch("select review_status, approval_revoked is null as unheld, count(*) from questions where id=any($1::uuid[]) group by 1,2", [i["id"] for i in items]))
asyncio.run(main())
