"""Kids questions for the empty catalog topics (founder 2026-12-22: more topics and languages). Writer Opus 5.6 on the subscription.
  facts  : one web writer per shared cell, English, every fact opened on a page -> gen/<cell>-en.json
  adapt  : sk, cs, uk versions of a cell written natively from the checked English facts (no web) -> gen/<cell>-<lang>.json
  native : fairy tales / sounds, written in each language with web sources -> gen/<cell>-<lang>.json
Resumable: an existing file is skipped. Stops new work at STOP_AT % weekly usage. Usage: write.py <parallel> [cell filter ...]"""
import concurrent.futures as cf, json, os, re, subprocess, sys, time
from pathlib import Path
RUN = Path(__file__).parent; REPO = RUN.parents[3]
sys.path[:0] = [str(REPO / "apps/quiz-pack-api"), str(REPO / "packages/shared")]
from app.audience import band_section
from quiz_shared.llm.session_cli import build_command, ensure_subscription_login, subprocess_env
ROUND = os.environ.get("ROUND", "")   # "b" = second round: new facts, files <cell>b-<lang>.json, first-round questions join the avoid list
from topics import CELLS, NATIVE, UK_ONLY, N, N_NATIVE, NAMES, NAME_IN, cell_id
STOP_AT = int(os.environ.get("STOP_AT", "82")); MODEL = "claude-opus-5-6"
AGE = {"kids_4_6": "4 to 6", "kids_7_9": "7 to 9", "kids_10_12": "10 to 12"}
SHAPES = {"kids_4_6": "Shapes: at most a third two-option (yes/no or a pick of two), about a quarter with 3 or 4 options, the rest short open (1 to 2 words).",
          "kids_7_9": "Shapes: about a quarter multiple choice (3 or 4 options), the rest open with one short spoken answer.",
          "kids_10_12": "Shapes: about a quarter multiple choice (3 or 4 options), the rest open with one short spoken answer."}
WHO = {"en": "British and American", "sk": "Slovak", "cs": "Czech", "uk": "Ukrainian"}
RULE = ("FACT CHOICE IS THE WHOLE JOB HERE. The player is a child of {age} with a parent. Choose a fact a child of this age can know from playing, watching, school or "
        "everyday life, or can guess with a bit of thought, and where hearing the answer delights them (a laugh, a 'wow, really?', a proud 'I knew it!'). Reject: record-keeping "
        "facts (dates, years, who was first, obscure or scientific names a child cannot say), numbers a child cannot picture, facts only adult fans or experts know, trick questions, and "
        "anything every child of this age surely knows already. Difficulty is judged against children of this age: about half clearly easy, the rest medium, no hard ones for 4 to 6 and "
        "hard only for a real gem in the older bands. Every question is read aloud: direct, short, one sentence (a second one only when the fact needs it), exactly right grammar, words an "
        "ordinary family really uses, no slang a parent would not know, nothing odd or forced. Exactly one right answer. The answer word must not appear in the question. "
        "Explanation: ONE short factual sentence a child understands, the fun 'why'; it may state only what the source excerpt states, no extra detail. "
        "No spoilers, nothing scary, no death, war, weapons, politics or real crimes. Never repeat a fact or an answer within the set or from the avoid list. ")
OUT = {"type": "object", "properties": {"questions": {"type": "array", "items": {"type": "object", "properties": {
    "n": {"type": "integer"}, "difficulty": {"enum": ["easy", "medium", "hard"]}, "shape": {"enum": ["two", "multi", "open"]}, "question": {"type": "string"},
    "options": {"type": "array", "items": {"type": "string"}, "description": "2 to 4 options, or empty for an open question"},
    "correct_answer": {"type": "string", "description": "the short answer; for options the exact text of the right one"},
    "alternative_answers": {"type": "array", "items": {"type": "string"}}, "explanation": {"type": "string"}, "source_url": {"type": "string"}, "source_excerpt": {"type": "string"}},
    "required": ["n", "difficulty", "shape", "question", "options", "correct_answer", "alternative_answers", "explanation", "source_url", "source_excerpt"]}}}, "required": ["questions"]}
LIVE = json.loads((RUN / "live-kids.json").read_text())
def usage():
    p = subprocess.run(["claude", "-p", "/usage"], capture_output=True, text=True, cwd="/tmp", timeout=90, stdin=subprocess.DEVNULL)
    m = re.search(r"Current week \(all models\): (\d+)%", p.stdout); return int(m.group(1)) if m else 0
def first(band, cat, lang):
    g = RUN / "gen" / f"{cell_id(band, cat)}-{lang}.json"
    return " | " + " | ".join(f"{q['question']} -> {q['correct_answer']}" for q in json.loads(g.read_text())) if ROUND and g.exists() else ""
LESSON = ("An independent editor rejected about 40 % of the first round as 'fine but plain'. Every fact here must earn a laugh, a wow or a proud 'I knew it!': prefer the funny, the surprising-but-guessable "
          "and what a child can check or act out; a textbook definition or a plain 'what is it called' is not enough. ") if ROUND else ""
def avoid(cat, lang):
    def a(r):
        po = json.loads(r["po"]) if r["po"] else None; x = json.loads(r["a"]); return po.get(x, x) if isinstance(po, dict) else x
    return " | ".join(f"{r['question']} -> {a(r)}" for r in LIVE if r["category"] == cat and r["language"] == lang) or "none"
def call(prompt, tools, turns, out, name):
    if out.exists(): return f"{name}: exists"
    if (u := usage()) >= STOP_AT: return f"{name}: STOP usage {u}%"
    t = time.time(); err = ""
    for _ in range(2):
        try: p = subprocess.run(build_command(MODEL, max_turns=turns, tools=tools, json_schema=OUT), input=prompt, capture_output=True, text=True, timeout=2400, env=subprocess_env())
        except subprocess.TimeoutExpired: err = "timeout"; continue
        try: rows = json.loads(p.stdout)["structured_output"]["questions"]
        except Exception: err = (p.stderr or p.stdout)[-300:]; continue
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=1)); return f"{name}: {len(rows)} rows, {int(time.time() - t)} s"
    return f"{name}: FAILED {err}"
SRC = ("SOURCES: every question MUST have source_url and source_excerpt. Find the fact on the web, open the page (WebFetch) and copy the excerpt word for word from it. Wikipedia first, then official or "
       "authoritative sites (NASA, museums, zoos, lego.com, minecraft.wiki for game facts, bulbapedia only when Wikipedia has nothing); no other fan sites, no blogs. One page can carry several "
       "questions, so open few pages and use them well. A fact you cannot find stated on a page is dropped. ")
def facts(c):
    band, cat, name, scope = c; cid = cell_id(band, cat) + ROUND
    p = (f"You are one of the best writers of children's quizzes. Write exactly {N} questions in English for the topic \"{name}\", children of {AGE[band]}.\n{band_section(band)}\nTOPIC: {scope}\n{SHAPES[band]}\n"
         + RULE.format(age=AGE[band]) + LESSON + "The questions will also be adapted into Slovak, Czech and Ukrainian, so choose facts that work in all four countries and do not hang on English words. " + SRC
         + f"\nAlready in the app for this topic (other ages too), do not ask these facts again: {avoid(cat, 'en')}{first(band, cat, 'en')}\nNumber the questions 1 to {N} in n.")
    return call(p, "WebSearch,WebFetch", 90, RUN / "gen" / f"{cid}-en.json", f"{cid}-en")
def adapt(c, lang):
    band, cat, _, scope = c; cid = cell_id(band, cat) + ROUND; src = RUN / "gen" / f"{cid}-en.json"
    if not src.exists(): return f"{cid}-{lang}: no English facts"
    p = (f"You write a children's quiz natively in {NAMES[lang]} for {WHO[lang]} families, topic \"{NAME_IN[cat][lang]}\", children of {AGE[band]}. Below are checked facts as English questions. Write each one anew in "
         f"{NAMES[lang]}, the way a {WHO[lang]} parent would really ask it aloud: think of the fact, not of the English sentence. Never a calque or stiff word order. Answers and options in the case and form that completes "
         f"the question naturally. Names of characters, animals and games as {WHO[lang]} children know them (official translation, otherwise the original). Skip a fact that does not work in {NAMES[lang]} or that "
         f"{WHO[lang]} children would not know; you may ask the same fact from a better side. Do not add any claim that is not in the English row or its excerpt. Keep n, source_url and source_excerpt of the row unchanged; "
         f"alternative_answers = other spoken forms in {NAMES[lang]}.\n{band_section(band)}\n" + RULE.format(age=AGE[band]) +
         ("Ukrainian: no Russianisms or surzhyk, nothing Russian. " if lang == "uk" else "Slovak: 'ťuknúť', never 'klepnúť'; no Czech words. " if lang == "sk" else "Czech: no Slovak words. ")
         + f"\nAlready in the app in {NAMES[lang]} for this topic, skip these facts: {avoid(cat, lang)}\nFACTS:\n" + src.read_text())
    return call(p, "", 4, RUN / "gen" / f"{cid}-{lang}.json", f"{cid}-{lang}")
def native(c, lang):
    band, cat, names, scope = c; cid = cell_id(band, cat) + ROUND
    p = (f"You are one of the best writers of children's quizzes. Write exactly {N_NATIVE} questions natively in {NAMES[lang]} for {WHO[lang]} families, topic \"{names[lang]}\", children of {AGE[band]}.\n{band_section(band)}\n"
         f"TOPIC: {scope.format(who=WHO[lang], lang=NAMES[lang])}\n{SHAPES[band]}\n" + RULE.format(age=AGE[band]) + LESSON + SRC + f"Already written, do not repeat: {first(band, cat, lang)} " +
         ("Ukrainian: no Russianisms or surzhyk, nothing Russian or Soviet-Russian (no Russian cartoons), no Russian sources. " if lang == "uk" else "") + f"Number the questions 1 to {N_NATIVE} in n.")
    return call(p, "WebSearch,WebFetch", 90, RUN / "gen" / f"{cid}-{lang}.json", f"{cid}-{lang}")
ensure_subscription_login(); par = int(sys.argv[1]); flt = sys.argv[2:]
want = lambda c: not flt or any(f in cell_id(c[0], c[1]) for f in flt)
def shared(c):
    r = [facts(c)]; print(r[0], flush=True)
    for l in ("sk", "cs", "uk"): print(adapt(c, l), flush=True)
with cf.ThreadPoolExecutor(par) as ex:
    fs = [ex.submit(shared, c) for c in CELLS if want(c)] + [ex.submit(lambda c=c, l=l: print(native(c, l), flush=True)) for c in NATIVE if want(c) for l in NAMES]
    for f in fs: f.result()
print("WRITE DONE", time.strftime("%H:%M"))
