"""Fun gate for a generated wave: the same independent Opus judge and prompt as judge.py, run on the raw candidates before
the costly web review. Only "good" rows go on. Writes judge/gate-<wave>.json {id: [verdict, reason]}. Resumable.
Usage: fun_gate.py <wave> <lang>"""
import glob, re
import json, subprocess, sys
from collections import Counter
from pathlib import Path
from quiz_shared.llm.session_cli import build_command, ensure_subscription_login, subprocess_env
RUN = Path(__file__).parent; wave, lang = sys.argv[1], sys.argv[2]
WHO = {"uk": "Ukraine", "en": "English-speaking countries (mainly the USA and the UK)", "sk": "Slovakia", "cs": "the Czech Republic"}[lang]
rows = []
for p in glob.glob(str(RUN / "gen" / f"{wave}-*.json")):
    if re.search(rf"{re.escape(wave)}-\d+\.json$", p):
        for q in json.loads(Path(p).read_text()):
            o = q.get("possible_answers"); o = list(o.values()) if isinstance(o, dict) else o
            rows.append({"id": q["id"], "category": q["category"], "question": q["question"], "a": q["correct_answer"], "o": " / ".join(o) if o else None})
out = RUN / "judge" / f"gate-{wave}.json"
done = json.loads(out.read_text()) if out.exists() else {}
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
              "Also weak: the fact rests on slang, a nickname or a saying many adults there have never heard, or the sentence sounds odd, forced or "
              "grammatically off when read aloud (= obscure); a real crime, scandal or political affair, even through a film about it (= dull). "
              "Popular TV, talent and reality shows are not niche: who won, who hosts, what happens in them is fine for ordinary adults. "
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
