"""Rehearsal: copy the rows to a throwaway LOCAL database and run the real gates (subscription) on the fixes there.
rehearse.py copy <prod url>  |  rehearse.py run <shard> <shards>"""
import asyncio, json, re, sys
from collections import Counter
from pathlib import Path
import asyncpg
run = Path(__file__).parent
LOCAL = "postgresql://quiz:quiz@localhost:5432/quiz_pack_fixes_dry"
fixes = json.loads((run / "fix/fixes.json").read_text())["fixes"]
async def copy(url):
    src, dst = await asyncpg.connect(re.sub(r"^postgresql\+\w+", "postgresql", url)), await asyncpg.connect(LOCAL)
    ids = sorted({f["id"] for f in fixes})
    async with src.transaction(readonly=True):
        rows = await src.fetch("select row_to_json(q)::text j from questions q where id = any($1::uuid[])", ids)
    await dst.execute("truncate questions cascade")
    # Same status as in production: the trigger only reacts to updates.
    for r in rows: await dst.execute("insert into questions select * from json_populate_record(null::questions, $1::json)", r["j"])
    print("copied", await dst.fetchval("select count(*) from questions"), dict(await dst.fetch("select review_status, count(*) from questions group by 1")))
async def go(k, n):
    from app.corpus import reviewed_fixes as rf
    from app.db.engine import build_engine
    from scripts.import_questions_json import _gate_options, add_factcheck_args
    import argparse
    p = argparse.ArgumentParser(); add_factcheck_args(p)
    opts = _gate_options(p.parse_args(["--factcheck", "subscription", "--paid-sample", "0"]))
    ids = sorted({f["id"] for f in fixes})[k::n]
    out = run / f"fix/rehearsal-{k}.jsonl"
    done = {json.loads(l)["id"] for l in out.read_text().splitlines()} if out.exists() else set()
    e = build_engine(LOCAL)
    def save(items):
        with out.open("a") as fh:
            for i in items: fh.write(json.dumps({x: i.get(x) for x in ("id", "state", "why")}) + "\n")
    items = await rf.apply_reviewed_fixes(e, [f for f in fixes if f["id"] in ids and f["id"] not in done], actor="rehearsal", reason="rehearsal", execute=True, gate_options=opts, on_chunk=save)
    print(k, Counter(i["state"] for i in items)); await e.dispose()
asyncio.run(copy(sys.argv[2]) if sys.argv[1] == "copy" else go(int(sys.argv[2]), int(sys.argv[3])))
