"""Independent two-pass review of one cell of this run (copy of ../uk-easy-2026-12-15/review.py, cells by wave and category).
Fresh `claude -p` contexts on the subscription.
  pass 1 (Opus, no tools): duplicates inside the cell / vs rows kept from other waves / vs the live corpus,
          voice-answerability, tone, plain wording, spoilers, policy, off-category, may-change.
  pass 2 (Sonnet, WebSearch+WebFetch, chunks): every kept row checked against its source page; ok | fix | drop.
Writes reviews/<wave>_<cat>.pass1.json, verify/<wave>_<cat>.json, reviews/<wave>_<cat>.json ({keep, drop, fix}).
Usage: review.py <wave> <lang> <cat>      (resumable: finished chunks in verify/<cell>.parts/ are reused)"""
import concurrent.futures as cf
import glob
import json
import re
import subprocess
import sys
from pathlib import Path

from quiz_shared.llm.session_cli import build_command, ensure_subscription_login, subprocess_env

RUN = Path(__file__).parent
MODEL = "claude-sonnet-5-5"   # pass 2 (web check)
MODEL1 = "claude-opus-5-5"    # pass 1 (judgment)
wave, lang, cat = sys.argv[1], sys.argv[2], sys.argv[3]
rnd = ""
cell = f"{wave}_{cat}"
CHUNK, PAR, TIMEOUT = 12, 3, 1500
# live lines the cell is compared with: its own category, and for the candidate new categories the related ones
REL = {"extra-winter-sports": r"sports|extra-winter-sports", "extra-football": r"sports|extra-football",
       "extra-myths": r"history|entertainment|movies-music|extra-myths",
       "extra-pokemon": r"entertainment|extra-video-games|extra-animation|extra-pokemon"}.get(cat, re.escape(cat))
KW = r"\| (" + REL + r")$"


def claude(prompt: str, schema: dict, tools: str, turns: int, model: str = MODEL) -> dict:
    cmd = build_command(model, max_turns=turns, tools=tools, json_schema=schema)
    last = ""
    for attempt in range(3):
        try:
            p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=TIMEOUT, env=subprocess_env())
        except subprocess.TimeoutExpired:
            last = "timeout"; continue
        if p.returncode != 0:
            last = (p.stderr or p.stdout)[-400:]
            if re.search(r"session limit|hit your|limit reached|usage limit|rate.?limit", last, re.I):
                raise SystemExit(f"QUOTA {cell}: {last}")
            continue
        env = json.loads(p.stdout)
        if not tools:
            (RUN / "logs" / f"{cell}.pass1.raw.json").write_text(p.stdout)
        if isinstance(env.get("structured_output"), dict):
            return env["structured_output"]
        m = re.search(r"\{.*\}", env.get("result") or "", re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
        last = "no structured output"
    raise RuntimeError(f"{cell}: claude -p failed 3x: {last}")


def slim(q):
    return {k: q.get(k) for k in ("id", "question", "correct_answer", "alternative_answers", "possible_answers",
                                  "explanation", "source_url", "source_excerpt", "topic")}


def gen_rows(pattern):
    rows = []
    for p in sorted(glob.glob(str(RUN / "gen" / pattern))):
        if not p.endswith(".usage.json"):
            rows += json.loads(Path(p).read_text())
    return rows


themes = sorted({t["theme"] for t in json.loads((RUN / f"themes-{wave}.json").read_text())["themes"] if t["category"] == cat})
wave_files = lambda w: [p for p in sorted(glob.glob(str(RUN / "gen" / f"{w}-*.json"))) if re.search(rf"{re.escape(w)}-\d+\.json$", p)]
rows = [q for p in wave_files(wave) for q in json.loads(Path(p).read_text()) if q.get("category") == cat]
gate = json.loads((RUN / "judge" / f"gate-{wave}.json").read_text())   # fun gate: only "good" candidates are reviewed
rows = [q for q in rows if gate.get(q["id"], ["", ""])[0] == "good"]
# rows of the same language and category kept by reviews of other waves count as "already in the set"
kept_before = []
for rp in glob.glob(str(RUN / "reviews" / f"*_{cat}.json")):
    w = Path(rp).stem.rsplit("_", 1)[0]
    if rp.endswith(".pass1.json") or w == wave:
        continue
    keep = set(json.loads(Path(rp).read_text())["keep"])
    kept_before += [q for p in wave_files(w) for q in json.loads(Path(p).read_text()) if q["id"] in keep and q["language"] == lang]
live = [l for l in (RUN / "live" / f"live-{lang}.txt").read_text().splitlines() if re.search(KW, l, re.I)]

SPOILER_RULE = (
    "SPOILER CHECK (founder, emphatic): players use this quiz before watching new films and series. Drop a row if its question, "
    "answer, options or explanation mention or imply an ending, twist, betrayal, secret identity or who wins or survives, in ANY "
    "film, series or game, and above all in titles of 2026 (The Odyssey film, the Netflix Pride and Prejudice series, Tykha Nava "
    "and the like): for those only cast, makers, production and facts public before release are allowed. Plots of ancient myths "
    "and of novels older than a hundred years are common knowledge and are not spoilers. When in doubt, drop."
)

# ---------- pass 1 ----------
p1_path = RUN / "reviews" / f"{cell}.pass1.json"
if p1_path.exists():
    p1 = json.loads(p1_path.read_text())
else:
    schema1 = {"type": "object", "properties": {"rows": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "why": {"type": "string", "enum": [
            "ok", "dup_set", "dup_live", "not_voice", "tone", "may_change", "off_category", "spoiler", "violence",
            "hard_name", "fact_doubt"]}, "note": {"type": "string"}}, "required": ["id", "why"]}}},
        "required": ["rows"]}
    prompt1 = f"""You review quiz questions for Trubbo, a voice quiz app (players answer aloud). Category {cat}, language {lang}.
Subtopics of the category: {json.dumps(themes, ensure_ascii=False)}

Judge EVERY candidate row, one entry per id: why = "ok" to keep, otherwise the drop reason. Drop reasons:
- dup_set: asks the same fact or has essentially the same answer as another candidate or as a row in ALREADY_KEPT (keep the better one of a candidate pair, drop the other).
- dup_live: same fact as a line in LIVE (questions already live in the app).
- not_voice: answer cannot be given clearly by voice in one short phrase (long phrase, list, spelling-dependent, several defensible answers).
- tone: rests on slang, a nickname or a saying many ordinary adults of the country have never heard, a wrong verb or case, an odd or forced sentence, cliche everyone knows, boring, preachy, or text that sounds machine-written; for sk/cs also clearly translated rather than native, or Czech/Slovak mixed up; for uk also clearly translated, Russianisms or surzhyk, a name not in the form Ukrainians use. In every language: a question that is not plain and direct (a story or long lead-in before the question; most questions must be one short sentence).
- may_change: answer can change with time (current records, 'latest', ongoing counts).
- off_category: not about the category.
- spoiler: see SPOILER CHECK below.
- violence: dwells on death, killing, cruelty, crime, weapons, a disaster or another unpleasant subject; also anything about current politics or a war of our time.
- hard_name: the expected spoken answer is a long or hard foreign or invented term that an ordinary player could not say aloud.
- fact_doubt: you are fairly sure the fact is wrong.
For uk: nothing about the war with Russia, no Russian sources, no Russian subjects.
{SPOILER_RULE}
Also no current politics or wars. Be strict but do not drop good, surprising, sourced rows without a reason.

CANDIDATES: {json.dumps([dict(slim(q), id=q["id"][:8]) for q in rows], ensure_ascii=False)}
ALREADY_KEPT: {json.dumps([q['question'] + ' -> ' + q['correct_answer'] for q in kept_before], ensure_ascii=False)}
LIVE: {json.dumps(live, ensure_ascii=False)}
Return JSON {{"rows": [{{"id","why","note"}}]}} with every candidate id exactly once, in candidate order."""
    norm = lambda a: re.sub(r"[^\w]", "", a.lower())
    by = {}
    for q in rows:
        by.setdefault(norm(q["correct_answer"]), []).append(q["id"][:8])
    same = [v for v in by.values() if len(v) > 1]
    prompt1 += f"\nCandidate groups with the same answer (check these for duplicates first): {json.dumps(same)}"
    full = {q["id"][:8]: q["id"] for q in rows}
    fix_ids = lambda res: [dict(r, id=full.get(r["id"][:8], r["id"])) for r in res["rows"]]
    res1 = {"rows": fix_ids(claude(prompt1, schema1, "", 3, MODEL1))}
    p1 = {"drop": [r for r in res1["rows"] if r["why"] != "ok"]}
    if not p1["drop"] and len(rows) > 30:
        print(f"{cell} pass1 returned no drops for {len(rows)} rows; retrying once", flush=True)
        res1 = {"rows": fix_ids(claude(prompt1 + "\nAn earlier reading dropped nothing, which is very unlikely for this many generated rows: read every row critically.", schema1, "", 3, MODEL1))}
        p1 = {"drop": [r for r in res1["rows"] if r["why"] != "ok"]}
    seen1 = {r["id"] for r in res1["rows"]}
    if len(seen1 & {q["id"] for q in rows}) < len(rows):
        print(f"{cell} pass1 judged {len(seen1)} of {len(rows)} rows; unjudged rows go to pass 2", flush=True)
    ids = {q["id"] for q in rows}
    dropped = {d["id"] for d in p1["drop"]}
    p1["keep"] = [i for i in ids if i not in dropped]  # any row the model forgot to list stays for pass 2
    p1_path.write_text(json.dumps(p1, ensure_ascii=False, indent=1))
print(f"{cell} pass1: {len(rows)} -> keep {len(p1['keep'])}", flush=True)

# ---------- pass 2 ----------
keep1 = [q for q in rows if q["id"] in set(p1["keep"])]
parts = RUN / "verify" / f"{cell}.parts"
parts.mkdir(parents=True, exist_ok=True)
loc = {"sk": "Slovak", "cs": "Czech", "en": "English", "uk": "Ukrainian"}[lang]
schema2 = {"type": "object", "properties": {"rows": {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "string"}, "verdict": {"type": "string", "enum": ["ok", "fix", "drop"]},
    "spoiler": {"type": "boolean"}, "reason": {"type": "string"},
    "fix": {"type": ["object", "null"]}, "evidence_url": {"type": "string"}},
    "required": ["id", "verdict", "spoiler", "reason", "evidence_url"]}}}, "required": ["rows"]}


def verify_chunk(k, chunk):
    out = parts / f"{k:03d}.json"
    prompt2 = f"""You verify quiz questions before they reach App Store players (Trubbo voice quiz, category {cat}, language {lang}). You did not write them. Today is 2026-12-22; your own knowledge may predate 2026, so check every recent fact (2025-2026 sports results, games, films, casting, awards, records) on the web, never from memory.
For EVERY row decide with evidence from the web (the row's source_url first; fetch each distinct URL once; if the page does not support the fact, search for a better source):
- ok: the premise and the correct answer are both supported by a reliable page (Wikipedia in any language or an official/authoritative site; fan wikis alone do not count unless the fact is plainly the work's own content and you are certain).
- fix: the fact is right but something small is wrong and you can state the exact correction: wrong local name, a distractor that is also correct, a number slightly off, a missing accepted alternative answer, or a better source_url. Give corrected field values in "fix" (allowed fields: question, correct_answer, alternative_answers, possible_answers, explanation, source_url, source_excerpt). For multiple choice, correct_answer must equal one option text exactly.
- drop: wrong, unverifiable, ambiguous (more than one defensible answer), or likely to change over time.
{"Also check that names of characters, films, books, places and dubbing are the official " + loc + " ones (or what " + loc + " players actually use); a wrong local name is fix if you can source the right one, else drop. The text must read as native " + loc + "." if lang != "en" else ""}
{SPOILER_RULE}
Set "spoiler": true and verdict drop for any spoiler.
Never judge from memory alone when a page can be checked. Do not rewrite style; only facts. Every row appears exactly once.
ROWS: {json.dumps([slim(q) for q in chunk], ensure_ascii=False)}
Return JSON {{"rows": [{{"id","verdict","spoiler","reason","fix","evidence_url"}}]}}."""
    res = claude(prompt2, schema2, "WebSearch,WebFetch", 60)
    out.write_text(json.dumps(res["rows"], ensure_ascii=False, indent=1))
    return res["rows"]


ensure_subscription_login()
done = {}
for f in sorted(parts.glob("*.json")):
    for r in json.loads(f.read_text()):
        done[r["id"]] = r
todo = [q for q in keep1 if q["id"] not in done]
base = len(list(parts.glob("*.json")))
chunks = [todo[i:i + CHUNK] for i in range(0, len(todo), CHUNK)]
with cf.ThreadPoolExecutor(PAR) as ex:
    results = list(ex.map(lambda a: verify_chunk(base + a[0], a[1]), enumerate(chunks)))
ver = dict(done)
ver.update({r["id"]: r for rs in results for r in rs})
(RUN / "verify" / f"{cell}.json").write_text(json.dumps([ver[q["id"]] for q in keep1 if q["id"] in ver], ensure_ascii=False, indent=1))

keep, drop, fix = [], [{"id": d["id"], "why": d["why"], "note": d.get("note", ""), "pass": 1} for d in p1["drop"]], []
for q in keep1:
    v = ver.get(q["id"])
    if v is None:
        drop.append({"id": q["id"], "why": "not_verified", "note": "missing from pass 2 output", "pass": 2}); continue
    if v["verdict"] == "drop" or v.get("spoiler"):
        drop.append({"id": q["id"], "why": "spoiler" if v.get("spoiler") else "verify_drop", "note": v["reason"], "pass": 2}); continue
    keep.append(q["id"])
    for f, val in (v.get("fix") or {}).items():
        if f in ("question", "correct_answer", "alternative_answers", "possible_answers", "explanation", "source_url", "source_excerpt"):
            fix.append({"id": q["id"], "field": f, "new": val, "why": v["reason"]})
(RUN / "reviews" / f"{cell}.json").write_text(json.dumps({"keep": keep, "drop": drop, "fix": fix}, ensure_ascii=False, indent=1))
from collections import Counter
print(f"{cell}: gen {len(rows)} keep {len(keep)} fix {len({f['id'] for f in fix})} drops {dict(Counter(d['why'] for d in drop))}", flush=True)
