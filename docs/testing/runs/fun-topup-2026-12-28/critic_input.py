"""READ-ONLY: approved rows of this run (critic/rows-<langs>.json) and short questions archived as weak on 2026-12-22 (critic/controls.json).
Usage: ro.sh critic_input.py en,sk,cs"""
import os, sys, asyncio, json
RUN = os.path.dirname(os.path.abspath(__file__))
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False); await c.execute("set default_transaction_read_only=on")
    cols = "id::text, language, category, difficulty, question, correct_answer, possible_answers, explanation"
    val = lambda v: json.loads(v) if isinstance(v, str) and (v[:1] in '"[{' or v == 'null') else v
    fix = lambda r: {**dict(r), "correct_answer": val(r["correct_answer"]), "possible_answers": val(r["possible_answers"])}
    langs = sys.argv[1].split(",")
    rows = [fix(r) for r in await c.fetch(f"select {cols} from questions where tags::text like '%fun-topup-2026-12-28%' and review_status='approved' and language = any($1)", langs)]
    ids = [x["id"] for x in json.load(open(f"{RUN}/../fun-topup-2026-12-22/judge/archived-ids.json"))]
    weak = [fix(r) for r in await c.fetch(f"select {cols} from questions where id::text = any($1) and length(question) < 110", ids)]
    json.dump(rows, open(f"{RUN}/critic/rows-{'-'.join(langs)}.json", "w"), ensure_ascii=False, indent=1); json.dump(weak, open(f"{RUN}/critic/controls.json", "w"), ensure_ascii=False, indent=1)
    from collections import Counter
    print(len(rows), Counter(r["language"] for r in rows), "controls", Counter(r["language"] for r in weak)); print(rows[0]); print(next(r for r in rows if r["possible_answers"]))
asyncio.run(main())
