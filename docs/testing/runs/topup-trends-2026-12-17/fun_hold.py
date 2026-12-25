"""Move rows the independent fun check (judge.py) called weak out of the App Store version (founder 2026-12-18:
keep the 12-17 questions, drop the dull and too hard ones; rule confirmed 2026-12-20). The row becomes pending_review
(beta keeps it) with approval_revoked = {kind: "fun_hold", ...}; undo = set review_status back to 'approved' for the
ids in judge/held-ids.json. An extra category never drops under FLOOR approved rows in a language (60 are needed to
show it). Rows with translations are skipped. Usage: fun_hold.py [--execute]   (default: dry run)"""
import os, sys, asyncio, json, datetime
RUN = os.path.dirname(__file__); FLOOR = 62; EXEC = "--execute" in sys.argv
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    if not EXEC: await c.execute("set default_transaction_read_only=on")
    held, at = [], datetime.datetime.now(datetime.timezone.utc).isoformat()
    for l in ["sk", "cs", "en", "uk"]:
        v = json.load(open(f"{RUN}/judge/verdict-{l}.json"))
        weak = {i: r for i, (verdict, r) in v.items() if verdict == "weak"}
        rows = await c.fetch("select q.id::text, q.category, q.reviewed_by, q.approval_revoked::text prev, "
                             "exists(select 1 from question_translations t where t.question_id = q.id) tr "
                             "from questions q where q.id::text = any($1) and q.review_status='approved' and q.language=$2", list(weak), l)
        counts = {r["category"]: r["n"] for r in await c.fetch(
            "select category, count(*) n from questions where language=$1 and review_status='approved' group by 1", l)}
        for r in rows:
            cat = r["category"]
            if r["tr"]: print("skip (has translations)", r["id"]); continue
            if cat.startswith("extra-") and counts[cat] <= FLOOR: continue
            rec = {"kind": "fun_hold", "at": at, "by": "session-a0-fun-check", "reason": weak[r["id"]],
                   "approved_by": r["reviewed_by"], "previous": json.loads(r["prev"]) if r["prev"] else None}
            if EXEC:
                res = await c.execute("update questions set review_status='pending_review', approval_revoked=$2::jsonb "
                                      "where id::text=$1 and review_status='approved'", r["id"], json.dumps(rec))
                if not res.endswith(" 1"): continue
            counts[cat] -= 1; held.append({"id": r["id"], "language": l, "category": cat, "reason": weak[r["id"]]})
        left = {k: n for k, n in sorted(counts.items()) if k.startswith("extra-")}
        n_l = sum(1 for h in held if h["language"] == l)
        print(l, f"weak {len(weak)} still approved {len(rows)} -> held {n_l}; kept weak because of the floor {len(rows) - n_l}; extra approved after: {left}")
    if EXEC: json.dump(held, open(f"{RUN}/judge/held-ids.json", "w"), ensure_ascii=False, indent=0)
    print("EXECUTED" if EXEC else "DRY RUN", len(held))
asyncio.run(main())
