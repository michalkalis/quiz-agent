"""Fun check of the whole core stock (copy of ../topup-trends-2026-12-17/judge.py, input from dump_stock.py).
Original: Independent fun check of the 12-17 rows already live (founder 2026-12-18/20: the facts themselves were the problem;
rule confirmed on wave fun1). A fresh Opus context judges each approved row against the confirmed fact-choice rule.
Reads judge/input-<lang>.json, writes judge/verdict-<lang>.json {id: [verdict, reason]}. Resumable. Read-only on prod.
Usage: judge.py <lang>"""
import json, subprocess, sys
from collections import Counter
from pathlib import Path
from quiz_shared.llm.session_cli import build_command, ensure_subscription_login, subprocess_env
RUN = Path(__file__).parent; lang = sys.argv[1]
WHO = {"uk": "Ukraine", "en": "English-speaking countries (mainly the USA and the UK)", "sk": "Slovakia", "cs": "the Czech Republic"}[lang]
rows = json.loads((RUN / "judge" / f"input-{lang}.json").read_text())
out = RUN / "judge" / f"verdict-{lang}.json"
done = json.loads(out.read_text()) if out.exists() else {}
done.update({r["id"]: r["prev"] for r in rows if r.get("prev") and r["id"] not in done})  # judged on 12-18 with the same prompt
out.write_text(json.dumps(done, ensure_ascii=False))  # also when nothing is left to judge
rows = [r for r in rows if not r["category"].startswith(("extra-", "family-"))]
rows = sorted([r for r in rows if r["id"] not in done], key=lambda r: r["category"])
REASONS = ["obscure", "too_hard", "dull", "record_trivia", "foreign_detail", "fans_only"]
schema = {"type": "object", "properties": {"rows": {"type": "array", "items": {"type": "object", "properties": {
    "n": {"type": "integer"}, "verdict": {"enum": ["good", "ok", "weak"]}, "reason": {"enum": REASONS + [""]}},
    "required": ["n", "verdict", "reason"]}}}, "required": ["rows"]}
ensure_subscription_login()
for i in range(0, len(rows), 50):
    chunk = rows[i:i + 50]
    lines = []
    for n, q in enumerate(chunk, 1):
        fans = f" [fan category {q['category'][6:]}: players chose it, judge for casual fans of it]" if q["category"].startswith("extra-") else ""
        lines.append(f"{n}. {q['question']} => {q['a']}" + (f" (options: {q['o']})" if q.get("o") and q["o"] != "null" else "") + fans)
    prompt = (f"You judge whether quiz questions are fun for a group of ordinary adults in {WHO} playing aloud together (not quiz fans). "
              "A question is fun when it is about something they have heard of and the answer is either known to most of them or can be "
              "worked out or guessed with a bit of thought, and hearing the answer feels good (a small surprise, a smile, 'of course!'). "
              "It is weak when it is: record-keeping trivia (exact years, who was first, minor names, numbers nobody remembers) = record_trivia; "
              "a custom or detail of a foreign country people here never meet = foreign_detail; a fact only real fans or experts know "
              "(for a fan category: only hard-core fans, not casual ones) = fans_only; about a subject most have never heard of = obscure; "
              "nearly impossible to answer or guess = too_hard; simply dull even when known = dull. "
              "Verdicts: good = clearly fun; ok = acceptable, nobody minds it; weak = the group would shrug or groan, it should not be served. "
              "Be honest, not generous: weak is the right verdict for random facts. Judge each question on its own.\n" + "\n".join(lines) +
              '\nReturn JSON {"rows": [{"n", "verdict", "reason"}]} with every number exactly once; reason is "" unless the verdict is weak.')
    cmd = build_command("claude-opus-5-5", max_turns=3, tools="", json_schema=schema)
    res = None
    for attempt in range(3):
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=1200, env=subprocess_env())
        try:
            res = json.loads(p.stdout)["structured_output"]["rows"]; break
        except Exception:
            res = None
    if res is None:
        raise SystemExit(f"judge {lang}: no output for chunk {i}: {(p.stderr or p.stdout)[-300:]}")
    for r in res:
        if 1 <= r["n"] <= len(chunk):
            done[chunk[r["n"] - 1]["id"]] = [r["verdict"], r["reason"]]
    out.write_text(json.dumps(done, ensure_ascii=False))
print(f"judge {lang}: {len(done)}", dict(Counter(v[0] for v in done.values())), flush=True)
