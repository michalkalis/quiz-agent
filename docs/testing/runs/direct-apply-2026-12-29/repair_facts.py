"""Second chance for texts the gates held: fix exactly what the gate named (almost always a side detail in the explanation), then they go through the same gates again.
repair_facts.py <round> <shards>   writes shard-r<round><k>.json for apply.sh; subscription only, no game write. An item is repaired once."""
import asyncio, copy, glob, json, re, sys
from collections import Counter
from pathlib import Path
from quiz_shared.llm import factory
run = Path(__file__).parent; rnd, k = sys.argv[1], int(sys.argv[2])
P = """You repair quiz questions that a fact-checker or a native proofreader held. Each item has the question, the fixed correct answer and options, the explanation, the source excerpt and `findings` (what was wrong; "confidence below bar" means nothing concrete was wrong but some side detail could not be confirmed).
- Fix exactly what the findings name. A claim that is contradicted or unsupported is removed, never replaced by another guess. With "confidence below bar" remove every side detail that is not obviously supported: numbers, causes, superlatives, anecdotes, second facts.
- `explanation` becomes one or two short plain spoken sentences that say why the answer is right, with facts from the old explanation or the source excerpt only. It must not merely repeat the answer when something certain can be said, but a plain sentence beats a risky one.
- `question` stays word for word unless a finding is about the question; then make the smallest fix. It asks the same fact, directly and without decoration; the given answer must stay the only right answer and fit grammatically.
- Same language as the item, natural for a native speaker, no calques.
- Some findings are pedantic or misread the item (a local title, an answer the finding itself confirms). Then make the wording precise so that the objection no longer applies: name the country, the year or the exact thing, drop the disputed clause.
- When the given answer itself is really wrong, or the question would need a different answer, return `"status":"skip"`.
Return only JSON: {"items":[{"n":1,"status":"ok","question":"...","explanation":"..."}]}

"""
async def main():
    # Last round: only the texts whose facts were contradicted, from their latest state and latest finding.
    ids = {x["id"] for x in json.load(open(run / "not-written.json")) if "contradicted" in x["why"]}; last = {}
    for f in [*sorted(glob.glob(str(run / "shard-[abc]*.json"))), str(run / "parents.json"), *sorted(glob.glob(str(run / "shard-r[123]*.json")))]:
        d = json.load(open(f)); meta = {x: y for x, y in d.items() if x != "items"}
        for i in d["items"]:
            if i["id"] in ids: last[i["id"]] = i
    items = list(last.values())
    items.sort(key=lambda i: i["lang"]); llm = factory.chat_model("session:claude-opus-5-5"); sem = asyncio.Semaphore(8); out, n = [], Counter()
    async def one(b):
        body = []
        for x, i in enumerate(b, 1):
            g = i.get("gate_record") or {}; fc = g.get("fact_check") or {}
            body.append({"n": x, "language": i["lang"], "question": i["rewrite"]["question"], "correct_answer": i["correct_answer"], "options": i["possible_answers"], "explanation": i["rewrite"]["explanation"], "source_excerpt": i["source_excerpt"], "findings": [*((g.get("language") or {}).get("findings") or []), *(fc.get("findings") or []), *(fc.get("hold_reasons") or [])]})
        async with sem:
            for _ in range(2):
                try: got = json.loads(re.search(r"\{.*\}", factory.message_text(await llm.ainvoke(P + json.dumps(body, ensure_ascii=False))), re.S).group(0))["items"]; break
                except Exception as e: got = []; print("retry", type(e).__name__, flush=True)
        for r in got:
            i = copy.deepcopy(b[r["n"] - 1]); n[r["status"]] += 1
            if r["status"] != "ok": continue
            i["first_hold"] = {x: i.pop(x, None) for x in ("apply", "gate_reason", "gate_record")}
            i["rewrite"].update(question=r["question"], explanation=r["explanation"]); out.append(i)
    await asyncio.gather(*(one(items[s:s + 10]) for s in range(0, len(items), 10)))
    for x in range(k): (run / f"shard-r{rnd}{x}.json").write_text(json.dumps({**meta, "items": out[x::k]}, ensure_ascii=False, indent=1))
    print("held", len(items), dict(n), "to gate", len(out), Counter(i["lang"] for i in out))
asyncio.run(main())
