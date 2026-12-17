"""READ-ONLY dump of approved and pending question text per language, for the reviewers' duplicate check."""
import os, sys, asyncio
from pathlib import Path
RUN = Path(sys.argv[1])
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False)
    await c.execute("set default_transaction_read_only=on")
    for l in ("uk", "en", "sk", "cs"):
        rows = await c.fetch("select question, correct_answer, category from questions where language=$1 and review_status in ('approved','pending_review')", l)
        (RUN / "live" / f"live-{l}.txt").write_text("\n".join(f"{r['question']} | {r['correct_answer']} | {r['category']}" for r in rows))
        print(l, len(rows))
asyncio.run(main())
