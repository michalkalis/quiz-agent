"""Independent editor (subscription, no writes): did the hand-written fixes keep the fact and the one right answer?"""
import asyncio, json, re, sys
from pathlib import Path
from quiz_shared.llm import factory
run = Path(__file__).parent
P = """You are an independent editor of a voice quiz. Each item has the OLD and the NEW version of one question.
Report a problem only if it is real:
- fact: NEW asks a different fact, or states something OLD (question, explanation, source excerpt) does not support
- answer: the given answer is no longer right, is not the only right answer, or does not fit the question grammatically
- leak: NEW gives the answer away in the question; or a wrong option could now also be right
- unclear: a listener who hears NEW once cannot tell what is asked
An answer stored as a key (a, b, c) means that option. Dropping a detail is fine.
JSON only: {"items":[{"n":<int>,"ok":true|false,"problem":"<kind: short reason, or empty>"}]}

"""
F = ("question", "possible_answers", "correct_answer", "explanation")
async def main():
    old = {r["id"]: r for g in json.loads((run/"fix/items.json").read_text()).values() for r in g}
    new = json.loads((run/(sys.argv[2] if len(sys.argv) > 2 else "fix/fixed-rows.json")).read_text())
    if len(sys.argv) > 1 and sys.argv[1] != "all": new = [r for r in new if r["id"][:8] in sys.argv[1].split(",")]
    llm, sem, bad, done = factory.chat_model("session:claude-opus-5-5"), asyncio.Semaphore(5), [], 0
    async def one(b):
        nonlocal done
        body = [{"n": n, "lang": r["lang"], "source_excerpt": r["source_excerpt"], "OLD": {f: old[r["id"]][f] for f in F}, "NEW": {f: r[f] for f in F}} for n, r in enumerate(b)]
        async with sem: t = factory.message_text(await llm.ainvoke(P + json.dumps(body, ensure_ascii=False)))
        for i in json.loads(t[t.find("{"):t.rfind("}")+1])["items"]:
            done += 1
            if not i["ok"]: bad.append((b[i["n"]]["id"][:8], i["problem"], b[i["n"]]["question"], b[i["n"]]["possible_answers"], b[i["n"]]["correct_answer"]))
    await asyncio.gather(*(one(new[s:s+20]) for s in range(0, len(new), 20)))
    print("checked", done, "of", len(new), "problems", len(bad))
    for x in bad: print(*x, sep=" | ")
asyncio.run(main())
