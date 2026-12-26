"""Language gate (subscription, no writes) over a JSON list of rows: langcheck.py in.json out.json"""
import asyncio, json, sys
from app.generation.language_gate import LanguageGate
SIZE = 8
async def main():
    rows = json.load(open(sys.argv[1]))
    for r in rows: r["language"] = r.get("language") or r["lang"]
    gate, sem = LanguageGate(), asyncio.Semaphore(4)
    print("model", gate.model, "rows", len(rows))
    async def one(s):
        async with sem:
            for r, v in zip(rows[s:s+SIZE], await gate.check(rows[s:s+SIZE])):
                r["lang_status"], r["lang_findings"] = v.status, v.findings
    await asyncio.gather(*(one(s) for s in range(0, len(rows), SIZE)))
    json.dump(rows, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
    from collections import Counter; print(Counter((r["lang"], r["lang_status"]) for r in rows))
asyncio.run(main())
