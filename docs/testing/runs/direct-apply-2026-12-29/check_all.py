"""Verify the proposed texts, then give each failed one a rewrite with the reason (subscription, no writes). Resumable: check_all.py <worklist> <verify|retry>"""
import asyncio, json, sys
from collections import Counter
from pathlib import Path
from app.corpus import shorten as sh
from app.corpus.shorten_llm import Shortener
p, mode = Path(sys.argv[1]), sys.argv[2]
async def main():
    d = json.loads(p.read_text()); s, sem = Shortener("session:claude-opus-5-5"), asyncio.Semaphore(8)
    if mode == "verify": todo, size = [i for i in d["items"] if i["state"] == "to_verify" or (i["state"] == sh.ERROR and i.get("rewrite"))], 12
    else: todo, size = [i for i in d["items"] if sh.wants_rewrite(i, retry_failed=True)], 8
    todo.sort(key=lambda i: (i["lang"], i["id"]))
    async def one(b):
        async with sem: await (s.verify_batch(b) if mode == "verify" else s.rewrite_batch(b))
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    await asyncio.gather(*(one(todo[k:k + size]) for k in range(0, len(todo), size)))
    print(mode, len(todo), Counter(i["state"] for i in d["items"]))
asyncio.run(main())
