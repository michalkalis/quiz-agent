"""Independent blind difficulty rating (founder 2026-12-15): a fresh Opus context that did not write the questions
estimates what share of players would answer each one; easy >= 60 %, medium 25-59 %, hard < 25 %.
Core categories: ordinary adults of the language's country. extra-* categories: casual fans who picked that category.
Rates every row kept by the reviews of a wave; writes verify/rate-<wave>.json {id: [percent, label]}. Resumable.
Usage: rate.py <wave> <lang>"""
import glob
import json
import re
import subprocess
import sys
from pathlib import Path

from quiz_shared.llm.session_cli import build_command, ensure_subscription_login, subprocess_env

RUN = Path(__file__).parent
wave, lang = sys.argv[1], sys.argv[2]
WHO = {"uk": "Ukraine", "en": "English-speaking countries (mainly the USA and the UK)", "sk": "Slovakia", "cs": "the Czech Republic"}[lang]
out_path = RUN / "verify" / f"rate-{wave}.json"
done = json.loads(out_path.read_text()) if out_path.exists() else {}
keep = set()
for rp in glob.glob(str(RUN / "reviews" / f"{wave}_*.json")):
    if not rp.endswith(".pass1.json"):
        keep |= set(json.loads(Path(rp).read_text())["keep"])
rows = [q for p in sorted(glob.glob(str(RUN / "gen" / f"{wave}-*.json"))) if re.search(r"-\d+\.json$", p)
        for q in json.loads(Path(p).read_text()) if q["id"] in keep and q["id"] not in done]
schema = {"type": "object", "properties": {"rows": {"type": "array", "items": {"type": "object", "properties": {
    "n": {"type": "integer"}, "pct": {"type": "integer"}}, "required": ["n", "pct"]}}}, "required": ["rows"]}
ensure_subscription_login()
for i in range(0, len(rows), 60):
    chunk = rows[i:i + 60]
    lines = []
    for n, q in enumerate(chunk, 1):
        opts = q.get("possible_answers")
        opts = list(opts.values()) if isinstance(opts, dict) else opts
        fans = f" [asked in the fan category {q['category'][6:]}: estimate among casual fans who chose it]" if q["category"].startswith("extra-") else ""
        lines.append(f"{n}. {q['question']} => \"{q['correct_answer']}\"" + (f" (options: {' / '.join(opts)})" if opts else "") + fans)
    prompt = (f"You estimate how hard quiz questions are. Players: ordinary adults in {WHO}, not quiz fans, answering aloud from memory "
              "(when options are listed they hear them and pick one). For each question give pct = the share of such players, 0 to 100, "
              "who would give the correct answer. Be honest and realistic: people forget school facts, names and years; guessing among "
              "three options alone gives about 33. Judge each question on its own.\n" + "\n".join(lines) +
              '\nReturn JSON {"rows": [{"n", "pct"}]} with every number exactly once.')
    cmd = build_command("claude-opus-5-5", max_turns=3, tools="", json_schema=schema)
    for attempt in range(3):
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=1200, env=subprocess_env())
        try:
            res = json.loads(p.stdout)["structured_output"]["rows"]; break
        except Exception:
            res = None
    if res is None:
        raise SystemExit(f"rate {wave}: no output for chunk {i}: {(p.stderr or p.stdout)[-300:]}")
    for r in res:
        if 1 <= r["n"] <= len(chunk):
            pct = r["pct"]
            done[chunk[r["n"] - 1]["id"]] = [pct, "easy" if pct >= 60 else "medium" if pct >= 25 else "hard"]
    out_path.write_text(json.dumps(done, ensure_ascii=False))
from collections import Counter
print(f"rate {wave}: {len(done)} rated", dict(Counter(v[1] for v in done.values())), flush=True)
