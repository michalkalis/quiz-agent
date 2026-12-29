"""Archive the 14 questions of critic/proposal.json (founder, 2026-12-29: "ano"). Row -> review_status 'archived' with the reason in
approval_revoked, as in ../fun-topup-2026-12-22/fun_archive.py; nothing is deleted. Usage: ro.sh founder_archive.py [--execute | --undo] (default: dry run)"""
import os, sys, asyncio, json, datetime
RUN = os.path.dirname(os.path.abspath(__file__)); EXEC = "--execute" in sys.argv; UNDO = "--undo" in sys.argv
KIND = "founder_archive_2026_12_29"
async def main():
    import asyncpg
    ids = json.load(open(f"{RUN}/critic/proposal.json"))["archive"]; assert len(ids) == 14
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    if UNDO:
        print("restored", await c.execute("update questions set review_status='approved', approval_revoked=nullif(approval_revoked->'previous', 'null'::jsonb) "
              "where id::text=any($1) and review_status='archived' and approval_revoked->>'kind'=$2", ids, KIND)); return
    tx = c.transaction(readonly=not EXEC); await tx.start()
    rows = await c.fetch("select id::text, language, question, reviewed_by, approval_revoked::text prev from questions where id::text=any($1) and review_status='approved'", ids)
    print("approved now", len(rows), "of", len(ids))
    if EXEC:
        for r in rows:
            rec = {"kind": KIND, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "by": "founder", "reason": "odd_or_dull",
                   "approved_by": r["reviewed_by"], "previous": json.loads(r["prev"]) if r["prev"] else None}
            res = await c.execute("update questions set review_status='archived', approval_revoked=$2::jsonb where id::text=$1 and review_status='approved'", r["id"], json.dumps(rec))
            assert res.endswith(" 1"), (r["id"], res)
        await tx.commit()
        print("status now", [tuple(x) for x in await c.fetch("select review_status, count(*) from questions where id::text=any($1) group by 1", ids)])
    else: await tx.rollback()
    print("EXECUTED" if EXEC else "DRY RUN")
asyncio.run(main())
