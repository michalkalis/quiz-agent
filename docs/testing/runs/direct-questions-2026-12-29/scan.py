"""Read-only: which live questions carry decoration ("pýtaj sa priamo, bez ozdôb", founder 2026-12-29)? Subscription only, writes nothing to the game.
scan.py in.json out.json [limit]   resumable: finished ids are kept in out.json"""
import asyncio, json, random, re, sys
from collections import Counter
from pathlib import Path
from quiz_shared.llm import factory
MODEL, SIZE = "session:claude-opus-5-5", 50
P = """You audit the wording of questions for a voice quiz. The owner's rule: ask directly, without decoration.
"Just ask what the sound is, directly, without cheesy additions. Nobody cares that it sounds 'as if someone were sawing wood'; it is unnecessary, irrelevant and puts people off."

For each question decide `v`:
- "direct": nothing to remove. Every part is needed to understand the question or to leave exactly one right answer.
- "needed": it has extra context, but without it the question would be ambiguous, unanswerable for an ordinary adult, or about a different thing. Keep it.
- "decorated": some words can go and the question still asks the same fact with the same single right answer.

Decoration is: a comparison or "as if" image, a mood or praise word ("legendary", "surprisingly", "cute", "unusual"), a scene or story, a second fact about the subject, talking to the player ("guess", "believe it or not"), a teaser ("What is it?" after a riddle), a clause that only repeats what the question already says.
NOT decoration: a name, year, country, work title, role or category word that tells apart two possible answers or tells the listener what kind of thing the subject is ("the painter", "the film"); a clue that is the only way an ordinary adult can work out the answer; the options of a multiple-choice question; the fact the question is about; a true/false statement itself; arithmetic data.
If only a part of the context is needed, it is "decorated": cut the rest and keep the needed part.
A comparison that merely helps to picture the thing ("like a doctor does with a broken arm") is decoration even in a children's question; a hint that children need in order to answer is not.
A short plain question is "direct" even if you could shave a word off. Use "decorated" only when a listener would notice the text got simpler.

For "decorated" also give: `cut` = the exact words that are decoration, `new` = the direct question in the same language, natural for a native speaker, same fact, same answer fitting grammatically, no added fact; `kind` = one of comparison, mood, story, second_fact, address, teaser, repetition; `size` = "word" when only one to three words go, "clause" when a clause or a sentence goes.
Return one object per question, only JSON: {"items":[{"n":1,"v":"direct"},{"n":2,"v":"decorated","kind":"...","size":"...","cut":"...","new":"..."}]}

"""
def key(r): return r["id"]
async def main():
    rows = json.load(open(sys.argv[1])); out = Path(sys.argv[2])
    done = json.loads(out.read_text()) if out.exists() else {}
    if len(sys.argv) > 3: rows = random.Random(7).sample(rows, int(sys.argv[3]))
    todo = [r for r in rows if done.get(r["id"], {}).get("q") != r["question"]]
    todo.sort(key=lambda r: (r["language"] or "en", r["id"]))
    llm = factory.chat_model(MODEL)
    sem = asyncio.Semaphore(8)
    async def one(chunk):
        async with sem:
            body = json.dumps([{"n": i, "lang": r["language"] or "en", "q": r["question"], "answer": r["correct_answer"], **({"options": r["possible_answers"]} if r["possible_answers"] else {})} for i, r in enumerate(chunk, 1)], ensure_ascii=False)
            for _ in range(2):
                try:
                    items = json.loads(re.search(r"\{.*\}", factory.message_text(await llm.ainvoke(P + body)), re.S).group(0))["items"]
                    got = {i["n"]: i for i in items}
                    if set(got) != set(range(1, len(chunk) + 1)): raise ValueError("missing items")
                    break
                except Exception as e: print("retry", type(e).__name__, str(e)[:80], flush=True); got = {}
            for n, i in got.items(): done[chunk[n - 1]["id"]] = {**{k: v for k, v in i.items() if k != "n"}, "q": chunk[n - 1]["question"]}
            out.write_text(json.dumps(done, ensure_ascii=False, indent=0))
    await asyncio.gather(*(one(todo[s:s + SIZE]) for s in range(0, len(todo), SIZE)))
    print("todo", len(todo), "done", len(done), Counter(v["v"] for v in done.values()))
asyncio.run(main())
