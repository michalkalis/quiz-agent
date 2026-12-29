"""Worklist for the founder-approved "no decoration" rewrites (2026-12-29): build.py <db url>. Read-only. -> batch.json (free), parents.json (English rows with a live stored translation)."""
import asyncio, json, sys
from collections import Counter
from pathlib import Path
from sqlalchemy import text
from app.corpus import shorten as sh
from app.db.engine import build_engine
run = Path(__file__).parent
SQL = text("SELECT q.id, q.id AS question_id, coalesce(q.language,'en') AS lang, q.category, q.type, q.question, q.possible_answers, q.correct_answer, q.alternative_answers, q.headline_answer, q.explanation, q.source_url, q.source_excerpt, q.review_status AS status, false AS held, exists(select 1 from question_translations t where t.question_id=q.id and t.status='approved') AS translated FROM questions q WHERE q.pack_id IS NULL AND q.review_status='approved' AND q.type <> 'audio'")
async def main():
    scan = {k: v for k, v in json.loads((run / "scan.json").read_text()).items() if v["v"] == "decorated"}
    e = build_engine(sys.argv[1])
    async with e.connect() as c: rows = {str(r["id"]): dict(r) for r in (await c.execute(SQL)).mappings().all()}
    await e.dispose(); out, parents, n = [], [], Counter()
    for i, v in scan.items():
        r = rows.get(i)
        if r is None: n["not live / audio"] += 1; continue
        if r["question"] != v["q"]: n["text changed"] += 1; continue
        it = sh._item("question", r); it["size"] = v.get("size"); it["attempts"] = 1
        it["rewrite"] = {"question": (v.get("new") or "").strip(), "explanation": (r["explanation"] or "").strip(), "form": "direct", "correct_answer": r["correct_answer"]}
        it["rewrite_meta"] = {"model": "session:claude-opus-5-5", "prompt_version": "direct-2026-12-29"}
        why = sh.post_check_reasons(it, it["rewrite"])
        it["state"] = sh.POSTCHECK_FAILED if why else "to_verify"
        if why: it["reason"] = "; ".join(why)
        n[it["state"]] += 1; (parents if r["translated"] else out).append(it)
    for name, items in (("batch", out), ("parents", parents)): (run / f"{name}.json").write_text(json.dumps({"meta": {}, "items": items}, ensure_ascii=False, indent=1, default=str))
    print(len(scan), dict(n), "batch", len(out), "parents", len(parents), Counter(i["reason"].split(":")[0] for i in out + parents if i.get("reason")))
asyncio.run(main())
