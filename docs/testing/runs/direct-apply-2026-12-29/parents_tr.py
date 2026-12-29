"""English questions with stored sk/cs translations: after the English text is written, give each translation the same direct wording and gate it.
parents_tr.py <db url> [--execute]   drafts are kept in parents-tr.json; subscription only."""
import asyncio, json, re, sys, uuid
from collections import Counter
from pathlib import Path
from sqlalchemy import select, text
from quiz_shared.llm import factory
from app.db.engine import build_engine
from app.db.models.question import QuestionRow
from scripts.translation_runner.verify import verify_rows
from scripts.translation_runner.workset import SOURCE_COLUMNS, row_source_hash
run = Path(__file__).parent; out = run / "parents-tr.json"; ex = "--execute" in sys.argv
P = """You keep the Slovak and Czech versions of English quiz questions in step with the English text. The English question was made direct: decoration was removed. For each item write the `question` and `explanation` in the item's language so that they say exactly what the new English says, in natural native wording (not a calque), one plain sentence where possible.
The answer and the options are fixed (given in the item's language): the question must fit `correct_answer` grammatically and must not give it away. Reuse the wording of the old translation wherever it still fits; keep names and terms as they are there. If the old explanation still matches the new English explanation, return it unchanged. Add no fact.
Return only JSON: {"items":[{"n":1,"question":"...","explanation":"..."}]}

"""
async def main():
    e = build_engine(sys.argv[1])
    par = {i["id"] for i in json.load(open(run / "parents.json"))["items"]}
    ids = sorted({i["id"] for f in [run / "parents.json", *run.glob("shard-r4*.json")] for i in json.load(open(f))["items"] if i["id"] in par and i.get("apply") == "approved"})
    ids += [i["id"] for i in map(json.loads, open(run / "fix/applied.jsonl")) if i["id"] in par and i["state"] == "approved"]
    async with e.connect() as c:
        rows = [dict(r) for r in (await c.execute(text("select t.id tid, t.question_id qid, t.language, t.status, t.question oldq, t.explanation oldx, t.correct_answer, t.possible_answers, q.question enq, q.explanation enx from question_translations t join questions q on q.id=t.question_id where t.question_id=any(:i) and t.status in ('approved','stale')"), {"i": [uuid.UUID(i) for i in ids]})).mappings()]
    done = json.loads(out.read_text()) if out.exists() else {}
    todo = [r for r in rows if str(r["tid"]) not in done]; llm = factory.chat_model("session:claude-opus-5-5"); sem = asyncio.Semaphore(6)
    async def one(b):
        body = [{"n": n, "language": r["language"], "english_question": r["enq"], "english_explanation": r["enx"], "old_question": r["oldq"], "old_explanation": r["oldx"], "correct_answer": r["correct_answer"], "options": r["possible_answers"]} for n, r in enumerate(b, 1)]
        async with sem: t = factory.message_text(await llm.ainvoke(P + json.dumps(body, ensure_ascii=False)))
        for i in json.loads(re.search(r"\{.*\}", t, re.S).group(0))["items"]:
            r = b[i["n"] - 1]; done[str(r["tid"])] = {"qid": str(r["qid"]), "lang": r["language"], "en": r["enq"], "old": r["oldq"], "oldx": r["oldx"], "question": i["question"], "explanation": i["explanation"], "was": r["status"]}
        out.write_text(json.dumps(done, ensure_ascii=False, indent=1))
    await asyncio.gather(*(one(todo[k:k + 10]) for k in range(0, len(todo), 10)))
    print("parents", len(ids), "translations", len(rows), "drafted", len(done))
    if ex:
        byl = {}
        for tid, d in done.items():
            if d.get("written"): continue
            async with e.begin() as c:
                src = dict((await c.execute(select(*(getattr(QuestionRow, n) for n in SOURCE_COLUMNS)).where(QuestionRow.id == uuid.UUID(d["qid"])))).mappings().one())
                n = (await c.execute(text("update question_translations set question=:q, explanation=:x, status='pending', source_hash=:h, updated_at=now() where id=:i and question=:old"), {"q": d["question"], "x": d["explanation"], "h": row_source_hash(src), "i": uuid.UUID(tid), "old": d["old"]})).rowcount
                if n: await c.execute(text("update questions set approved_languages=array_remove(approved_languages,:l) where id=:i"), {"l": d["lang"], "i": uuid.UUID(d["qid"])})
            d["written"] = bool(n); byl.setdefault(d["lang"], []).append(d["qid"])
        out.write_text(json.dumps(done, ensure_ascii=False, indent=1))
        for l, q in byl.items(): print(l, dict(await verify_rows(e, l, limit=len(q), question_ids=q)))
    async with e.connect() as c: print(Counter((r.language, r.status) for r in (await c.execute(text("select language,status from question_translations where question_id=any(:i)"), {"i": [uuid.UUID(i) for i in ids]})).all()))
    await e.dispose()
asyncio.run(main())
