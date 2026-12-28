"""Independent judge of kids questions (Opus 5.5 on the subscription): would a child of the band enjoy it, can they answer or guess, is it safe
and is the language right. Input: JSON list {id, question, options, answer, explanation, band, category}. Writes judge/<name>.json {id: [verdict, reason, note]}.
Usage: kids_judge.py <name> <lang> <input.json>   (resumable, chunks of 40, 3 in parallel)"""
import concurrent.futures as cf, json, subprocess, sys
from collections import Counter
from pathlib import Path
from quiz_shared.llm.session_cli import build_command, ensure_subscription_login, subprocess_env
RUN = Path(__file__).parent; name, lang, inp = sys.argv[1:4]
LANG = {"uk": "Ukrainian", "en": "English", "sk": "Slovak", "cs": "Czech"}[lang]
rows = json.loads(Path(inp).read_text()); out = RUN / "judge" / f"{name}.json"
done = json.loads(out.read_text()) if out.exists() else {}
rows = [r for r in rows if r["id"] not in done]
schema = {"type": "object", "properties": {"rows": {"type": "array", "items": {"type": "object", "properties": {"n": {"type": "integer"},
    "verdict": {"enum": ["good", "ok", "weak"]}, "reason": {"enum": ["", "too_hard", "too_obvious", "dull", "record_trivia", "unsafe", "spoiler", "language", "unclear", "wrong_fact", "two_answers"]},
    "note": {"type": "string"}}, "required": ["n", "verdict", "reason", "note"]}}}, "required": ["rows"]}
ensure_subscription_login()
def run(chunk):
    lines = [f"{n}. [{q['band'].replace('kids_', '').replace('_', '-')} years, {q['category'][7:]}] {q['question']}" + (f" (options: {q['options']})" if q.get("options") else "") + f" => {q['answer']} | explanation: {q['explanation']}" for n, q in enumerate(chunk, 1)]
    prompt = (f"You are a strict editor of a quiz a parent plays aloud with a child ({LANG}-speaking family). For each question judge for a child of the given age. "
        "good = the child can know it, guess it or reason it out, and the answer makes them laugh or say wow; ok = fine but plain; weak = should not be served. "
        "Weak reasons: too_hard (no path to the answer for this age); too_obvious; dull; record_trivia (years, numbers nobody pictures, who was first, obscure names); "
        "unsafe (scary, violent, death, war, romance, alcohol, anything unsafe to try); spoiler (an ending, death, betrayal or secret of a book, film or game); "
        f"language (a mistake, wrong case, calque or unnatural sentence in {LANG}, slang or a word the child or parent would not know); unclear; wrong_fact (you are fairly sure it is wrong); "
        "two_answers (another answer is just as right). Be honest, not generous. note: a few words only when weak, else empty.\n" + "\n".join(lines) +
        '\nReturn JSON {"rows": [{"n", "verdict", "reason", "note"}]} with every number exactly once.')
    for _ in range(3):
        p = subprocess.run(build_command("claude-opus-5-5", max_turns=3, tools="", json_schema=schema), input=prompt, capture_output=True, text=True, timeout=1200, env=subprocess_env())
        try: return {chunk[r["n"] - 1]["id"]: [r["verdict"], r["reason"], r["note"]] for r in json.loads(p.stdout)["structured_output"]["rows"] if 1 <= r["n"] <= len(chunk)}
        except Exception: pass
    raise SystemExit(f"judge {name}: no output: {(p.stderr or p.stdout)[-300:]}")
with cf.ThreadPoolExecutor(3) as ex:
    for d in ex.map(run, [rows[i:i + 40] for i in range(0, len(rows), 40)]):
        done.update(d); out.write_text(json.dumps(done, ensure_ascii=False, indent=0))
print(name, len(done), dict(Counter(v[0] for v in done.values())), dict(Counter(v[1] for v in done.values() if v[0] == "weak")))
