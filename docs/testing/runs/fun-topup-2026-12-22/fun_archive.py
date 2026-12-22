"""Archive the weak older questions (founder 2026-12-22, decision page 49: out of the App Store version AND the beta, kept
as archived rows so they can be re-rated or repaired later). Row -> review_status 'archived', approval_revoked
{kind: "fun_archive", reason, ...}; text, translations and embedding stay. All in one transaction.
KEEP / EXTRA = the founder's comments on the page. Usage: fun_archive.py [--execute | --undo]   (default: dry run)"""
import os, sys, asyncio, json, datetime, collections
RUN = os.path.dirname(os.path.abspath(__file__)); EXEC = "--execute" in sys.argv; UNDO = "--undo" in sys.argv
KEEP = {"43151ab7-0a08-46b0-8584-c3c8109085b1": "founder: SuperStar winner is knowable, reality shows are fun and not niche",
        "eb7d79e8-c699-4bc3-807c-20f9cb6ef5e8": "same rule: main theme of the current Farma season",
        "5e0f31f4-b198-4303-91d5-298f69af2e45": "same rule: SuperStar jury 2026 (cs)"}
EXTRA = {"63bfc989-eed2-42d3-b933-1bac3b794dfa": "founder: never heard of it, sounds odd (ski pizza, sk)",
         "a43ba6d4-164f-444a-a6ed-2dbb3874a932": "same fact as the sk ski pizza question (cs)"}
FRESH = ("select language, count(*) n from questions where review_status='approved' and category='entertainment' "
         "and created_at > now() - interval '14 days' group by 1 order by 1")
CORE = ("select language, category, count(*) n from questions where review_status='approved' and category not like 'extra-%' "
        "and category not like 'family-%' and pack_id is null group by 1,2")
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    out = f"{RUN}/judge/archived-ids.json"
    if UNDO:
        ids = [r["id"] for r in json.load(open(out))]
        print("restored", await c.execute("update questions set review_status='approved', approval_revoked=nullif(approval_revoked->'previous', 'null'::jsonb) "
              "where id::text=any($1) and review_status='archived' and approval_revoked->>'kind'='fun_archive'", ids)); return
    reason = {w["id"]: w["reason"] for l in ("en", "sk", "cs", "uk") for w in json.load(open(f"{RUN}/judge/weak-{l}.json"))}
    listed = len(reason)
    for i in KEEP: assert reason.pop(i, None), i
    reason.update({i: "founder_comment" for i in EXTRA})
    print("listed", listed, "kept", len(KEEP), "extra", len(EXTRA), "to archive", len(reason))
    tx = c.transaction(readonly=not EXEC); await tx.start()
    rows = await c.fetch("select id::text, language, category, question, review_status, reviewed_by, approval_revoked::text prev from questions where id::text=any($1)", list(reason))
    bad = [r["id"] for r in rows if r["review_status"] != "approved"]
    print("found", len(rows), "not approved now:", bad)
    todo = [r for r in rows if r["review_status"] == "approved"]
    print(dict(collections.Counter(r["language"] for r in todo)))
    gone = collections.Counter((r["language"], r["category"]) for r in todo)
    after = {(r["language"], r["category"]): r["n"] - gone[(r["language"], r["category"])] for r in await c.fetch(CORE)}
    print("smallest categories after:", sorted((n, *k) for k, n in after.items())[:6])
    if EXEC:
        at = datetime.datetime.now(datetime.timezone.utc).isoformat(); done = []
        for r in todo:
            p = json.loads(r["prev"]) if r["prev"] else None
            rec = {"kind": "fun_archive", "at": at, "by": "founder-page-49", "reason": reason[r["id"]], "approved_by": r["reviewed_by"], "previous": p}
            res = await c.execute("update questions set review_status='archived', approval_revoked=$2::jsonb where id::text=$1 and review_status='approved'", r["id"], json.dumps(rec))
            assert res.endswith(" 1"), (r["id"], res)
            done.append({"id": r["id"], "language": r["language"], "category": r["category"], "reason": reason[r["id"]], "question": r["question"]})
        json.dump(done, open(out, "w"), ensure_ascii=False, indent=0); await tx.commit()
        print("status now", [tuple(x) for x in await c.fetch("select review_status, count(*) from questions where id::text=any($1) group by 1", list(reason))],
              "kept rows", [tuple(x) for x in await c.fetch("select review_status, count(*) from questions where id::text=any($1) group by 1", list(KEEP))])
    else: await tx.rollback()
    print("entertainment added in 14 days, approved:", [tuple(x) for x in await c.fetch(FRESH)])
    print("EXECUTED" if EXEC else "DRY RUN")
asyncio.run(main())
