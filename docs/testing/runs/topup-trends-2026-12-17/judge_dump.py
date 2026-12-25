"""READ-ONLY: rows of the 12-17 waves (not fun1, not uk2) that are approved in prod -> judge/input-<lang>.json."""
import os, asyncio, json, glob, re
RUN = os.path.dirname(__file__)
async def main():
    import asyncpg
    ids = []
    for f in glob.glob(RUN + "/approved-*.json"):
        if re.search(r"approved-(fun1|uk2)_", f): continue
        ids += [q["id"] for q in json.load(open(f))]
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    await c.execute("set default_transaction_read_only=on")
    rows = await c.fetch("select id::text, language, category, difficulty, question, correct_answer::text a, possible_answers::text o from questions where id::text = any($1) and review_status='approved'", ids)
    os.makedirs(RUN + "/judge", exist_ok=True)
    by = {}
    for r in rows: by.setdefault(r["language"], []).append(dict(r))
    for l, rs in by.items():
        json.dump(rs, open(f"{RUN}/judge/input-{l}.json", "w"), ensure_ascii=False)
        print(l, len(rs))
asyncio.run(main())
