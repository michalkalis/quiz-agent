"""Twins of a merged wave, across categories and languages. Cross-language: sk and cs players also get the English questions (translated while playing), so a new sk/cs row that
asks the same fact as an English one (live, or new in fun2-en) would come up twice. Such sk/cs rows leave the approved files.
Opus on the subscription compares by meaning. Run after merge of fun2-en and the wave. 
Also removes a second new row with the same fact inside the wave (cells are reviewed one category at a time) and rows that
repeat a live or already merged row of the same language in another category. Usage: twins.py <wave> <lang>"""
import glob, json, subprocess, sys
from pathlib import Path
from quiz_shared.llm.session_cli import build_command, ensure_subscription_login, subprocess_env
RUN = Path(__file__).parent; wave, lang = sys.argv[1], sys.argv[2]
core = lambda l: [x for x in (RUN / "live" / f"live-{l}.txt").read_text().splitlines() if " | family-" not in x and (" | extra-" not in x or "-uk" in wave or wave.startswith("fun7"))]
def merged(l):
    return [f"{q['question']} | {q['correct_answer']} | {q['category']}" for p in sorted(glob.glob(str(RUN / f"approved-fun*-{l}_*.json"))) if f"approved-{wave}_" not in p for q in json.loads(Path(p).read_text())]
others = core(lang) + merged(lang) + (core("en") + merged("en") if lang in ("sk", "cs") else [])
schema = {"type": "object", "properties": {"twins": {"type": "array", "items": {"type": "object", "properties": {
    "n": {"type": "integer"}, "other": {"type": "string"}}, "required": ["n", "other"]}}}, "required": ["twins"]}
ensure_subscription_login()
files = sorted(glob.glob(str(RUN / f"approved-{wave}_*.json")))
rows = [q for p in files for q in json.loads(Path(p).read_text())]
prompt = ("Below are NEW quiz questions and EXISTING ones of the same app (some in another language). A player may get all of them. List every new "
          "question that asks the same fact as an EXISTING one, or as another NEW question with a lower number (same thing asked with the same "
          "answer, or the same surprise told from the other side), even when worded differently or in another language. Sharing only a subject or "
          "only an answer is not a twin.\nNEW:\n" + "\n".join(f"{i}. {q['question']} => {q['correct_answer']}" for i, q in enumerate(rows, 1))
          + "\nEXISTING:\n" + "\n".join(others) + '\nReturn JSON {"twins": [{"n", "other"}]} (other = text of the matching question); empty list if none.')
p = subprocess.run(build_command("claude-opus-5-5", max_turns=3, tools="", json_schema=schema), input=prompt, capture_output=True, text=True, timeout=1200, env=subprocess_env())
tw = {rows[t["n"] - 1]["id"]: t["other"] for t in json.loads(p.stdout)["structured_output"]["twins"] if 1 <= t["n"] <= len(rows)}
(RUN / "verify" / f"twins-{wave}.json").write_text(json.dumps([{"id": q["id"], "question": q["question"], "twin_of": tw[q["id"]]} for q in rows if q["id"] in tw], ensure_ascii=False, indent=1))
for f in files:
    d = json.loads(Path(f).read_text()); k = [q for q in d if q["id"] not in tw]
    Path(f).write_text(json.dumps(k, ensure_ascii=False, indent=1)); print(Path(f).name, len(d), "->", len(k))
