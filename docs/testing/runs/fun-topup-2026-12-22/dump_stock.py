"""READ-ONLY: every core-category question an App Store player of a language can get (own rows + approved translations of
approved English rows) -> judge/input-<lang>.json; plus live/live-<lang>.txt (all approved/pending text) for duplicate checks."""
import os, asyncio, json, collections, glob
RUN = os.path.dirname(os.path.abspath(__file__))
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False); await c.execute("set default_transaction_read_only=on")
    prev = {}
    for l in ("en", "sk", "cs", "uk"):
        prev.update(json.load(open(f"{RUN}/../topup-trends-2026-12-17/judge/verdict-{l}.json")))
    for f in glob.glob(f"{RUN}/judge/gate-*.json"):
        prev.update(json.load(open(f)))   # rows of this run were judged before the import
    for l in ("en", "sk", "cs", "uk"):
        own = [dict(r) for r in await c.fetch("select id::text, category, difficulty, question, correct_answer::text a, possible_answers::text o from questions where language=$1 and review_status='approved'", l)]
        tr = [dict(r) for r in await c.fetch("select q.id::text, q.category, q.difficulty, t.question, t.correct_answer::text a, t.possible_answers::text o from question_translations t join questions q on q.id=t.question_id where t.language=$1 and t.status='approved' and q.review_status='approved'", l)]
        for r in tr: r["tr"] = True
        rows = own + tr
        for r in rows: r["prev"] = None if r.get("tr") else prev.get(r["id"])
        json.dump(rows, open(f"{RUN}/judge/input-{l}.json", "w"), ensure_ascii=False)
        core = [r for r in rows if not r["category"].startswith(("extra-", "family-"))]
        t = collections.defaultdict(collections.Counter)
        for r in core: t[r["category"]][r["difficulty"]] += 1
        print(l, "own", len(own), "translated", len(tr), "core", len(core), "unjudged core", sum(1 for r in core if not r["prev"]))
        print("   ", {k: (sum(v.values()), v["easy"], v["medium"], v["hard"]) for k, v in sorted(t.items())})
        live = await c.fetch("select question, correct_answer::text correct_answer, category from questions where language=$1 and review_status in ('approved','pending_review') union all select t.question, t.correct_answer::text, q.category from question_translations t join questions q on q.id=t.question_id where t.language=$1 and t.status='approved' and q.review_status in ('approved','pending_review')", l)
        open(f"{RUN}/live/live-{l}.txt", "w").write("\n".join(f"{r['question']} | {r['correct_answer']} | {r['category']}" for r in live))
asyncio.run(main())
