"""READ-ONLY: turns critic/proposal.json (approved by the founder on 2026-12-29: "ano") into critic/fixes.json for apply_reviewed_fixes.py
and saves the full rows before the change to critic/before.json. Usage: ro.sh build_fixes.py"""
import os, asyncio, json
RUN = os.path.dirname(os.path.abspath(__file__))
OTHER = {  # id: (field, old part, new part)
    "c8e44a8c": ("explanation", "about 33 kilometres wide", "about 21 miles, or 33 kilometres, wide"),
    "3a74445b": ("possible_answers", "A grocery shop", "A grocery store"),
    "3624ebb7": ("correct_answer", "Na předním skle", "Na čelním skle"),
    "791cf1dd": ("possible_answers", "Svědek", "Hostinský"),
    "bcd077d0": ("explanation", "svoj slávny mesačný krok", "svoj slávny moonwalk")}
async def main():
    import asyncpg
    c = await asyncpg.connect(os.environ["LIVE_DSN"], ssl=False); await c.execute("set default_transaction_read_only=on")
    p = json.load(open(f"{RUN}/critic/proposal.json"))
    ids = p["archive"] + [f["id"] for f in p["fix"]]
    js = ("possible_answers", "correct_answer", "alternative_answers", "headline_answer")
    rows = {}
    for r in await c.fetch("select id::text, language, category, review_status, question, possible_answers, correct_answer, alternative_answers, headline_answer, explanation from questions where id::text=any($1)", ids):
        d = dict(r)
        for k in js:
            if isinstance(d[k], str) and (d[k][:1] in '"[{' or d[k] == "null"): d[k] = json.loads(d[k])
        rows[d["id"]] = d
    assert len(rows) == len(ids), (len(rows), len(ids))
    json.dump(rows, open(f"{RUN}/critic/before.json", "w"), ensure_ascii=False, indent=1)
    out = []
    for f in p["fix"]:
        r = rows[f["id"]]; put = lambda k, new: out.append({"id": r["id"], "field": k, "old": r[k], "new": new})
        if f["question"]: put("question", f["question"])
        have = {x.lower() for x in r["alternative_answers"] or []}
        extra = [a for a in f["accept"] if a.lower() not in have]   # the critic did not see the accepted answers; most were there already
        if extra: put("alternative_answers", list(r["alternative_answers"] or []) + extra)
        if f["other"]:
            k, a, b = OTHER[r["id"][:8]]; old = r[k]
            if isinstance(old, dict): assert a in old.values(); put(k, {x: b if v == a else v for x, v in old.items()})
            else: assert a in old, (a, old); put(k, old.replace(a, b))
            if k == "correct_answer" and r["headline_answer"]: put("headline_answer", r["headline_answer"].replace(a, b))
    json.dump({"fixes": out}, open(f"{RUN}/critic/fixes.json", "w"), ensure_ascii=False, indent=1)
    print(len(rows), "rows", {r["review_status"] for r in rows.values()}, len(out), "field fixes")
    for o in out: print(o["id"][:8], o["field"], json.dumps(o["old"], ensure_ascii=False), "->", json.dumps(o["new"], ensure_ascii=False))
asyncio.run(main())
