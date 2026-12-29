"""Independent check of proposed direct questions with the live shortening-verify prompt (subscription, no writes): check.py live.json scan.json out.json n seed"""
import asyncio, json, random, sys
from collections import Counter
from pathlib import Path
from quiz_shared.llm import factory
live, scan, out, n, seed = sys.argv[1:6]
R = {r["id"]: r for r in json.load(open(live))}
S = {k: v for k, v in json.load(open(scan)).items() if v["v"] == "decorated" and v.get("new") and k in R and R[k]["question"] == v["q"]}
import app.corpus.shorten_llm as sl
P = (Path(sl.__file__).parents[2] / "prompts/question_shorten_verify.md").read_text().replace("{languages}", "English, Slovak, Czech or Ukrainian")
async def main():
    ids = random.Random(int(seed)).sample(sorted(S), min(int(n), len(S))); llm, sem, res = factory.chat_model("session:claude-opus-5-5"), asyncio.Semaphore(8), {}
    async def one(b):
        items = [{"index": k, "language": R[i]["language"] or "en", "original_question": R[i]["question"], "shortened_question": S[i]["new"], "correct_answer": R[i]["correct_answer"], "alternative_answers": R[i]["alternative_answers"], "options": R[i]["possible_answers"], "explanation": R[i]["explanation"], "source_excerpt": R[i]["source_excerpt"]} for k, i in enumerate(b)]
        async with sem: t = factory.message_text(await llm.ainvoke(P.replace("{items}", json.dumps(items, ensure_ascii=False))))
        for v in json.loads(t[t.find("{"):t.rfind("}") + 1])["items"]: res[b[v["index"]]] = v
    for r in await asyncio.gather(*(one(ids[k:k + 13]) for k in range(0, len(ids), 13)), return_exceptions=True):
        if r: print("chunk failed", r)
    Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1)); print(len(res), Counter(v["verdict"] for v in res.values()))
    for i, v in res.items():
        if v["verdict"] != "pass": print(S[i]["size"], "|", R[i]["question"], "->", S[i]["new"], "|", v["reason"])
asyncio.run(main())
