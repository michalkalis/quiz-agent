"""Independent two-pass review of one generated cell (wave 2, #242). Fresh `claude -p` contexts on the subscription
(session_cli transport: API keys scrubbed, login checked), model pinned like wave 1's reviewers (Sonnet).
  pass 1 (no tools): duplicates inside the cell / vs earlier kept rounds / vs the live corpus, voice-answerability,
          tone, spoilers, violence, hard invented names, off-category, may-change.
  pass 2 (WebSearch+WebFetch, chunks): every kept row checked against its source page by a second reading;
          explicit spoiler check; sk/cs local names; ok | fix | drop.
Writes reviews/<cell>.pass1.json, verify/<cell>.json (per row), reviews/<cell>.json ({keep, drop, fix}) like wave 1.
Usage: review.py <cat> <lang> [round]      (resumable: finished chunks in verify/<cell>.parts/ are reused)"""
import concurrent.futures as cf
import glob
import json
import re
import subprocess
import sys
from pathlib import Path

from quiz_shared.llm.session_cli import build_command, ensure_subscription_login, subprocess_env

RUN = Path(__file__).parent
MODEL = "claude-sonnet-5-5"   # pass 2 (web check), as wave 1's reviewers
MODEL1 = "claude-opus-5-5"    # pass 1 (judgment: dups, tone, spoilers); Sonnet kept 88/88 incl. obvious dups on 12-02
cat, lang = sys.argv[1], sys.argv[2]
rnd = sys.argv[3] if len(sys.argv) > 3 else ""
cell = f"{cat}-{lang}" + (f"-t{rnd}" if rnd else "")
CHUNK, PAR, TIMEOUT = 12, 2, 1500

KW = {
    "extra-video-games": r"gta|grand theft|rockstar|video ?gam|videohr|hra|hry|hern|konzol|console|nintendo|mario|zelda|sonic|playstation|xbox|sega|atari|pong|pac-?man|tetris|minecraft|pok[eé]mon|kingdom come|mafia|arma|dayz|machinarium|warhorse|bohemia|lara croft|steam|valve|blizzard|e-?sport|game boy|switch|spectrum|commodore",
    "extra-hunger-games": r"hunger|panem|katniss|peeta|haymitch|collins|mockingjay|reprodrozd|drozdajk|lawrence|hutcherson|hemsworth|snow|district|dištrikt|kraj|zegler|songbird",
    "extra-dune": r"dun[ae]|herbert|arrakis|villeneuve|chalamet|zendaya|lynch|jodorowsk|zimmer|sandworm|červ|spice|kořen|koren|atreid|harkonn|fremen",
    "extra-fairy-tales": r"popel|popol|oříšk|oriešk|čert|perinbab|princezn|princezná|šafránkov|trávníček|vorlíček|troška|werich|pohád|rozpráv|bajaja|popolvár|sůl nad|soľ nad|moritzburg|zámk|zámok|hrad|gott|jakubisk|hollý|arabel",
    "extra-superheroes": r".",
    "extra-christmas": r"vianoc|vianoč|vánoc|vánoč|christmas|xmas|advent|mikul|nicholas|santa|ježiš|ježíš|stromč|stromeč|kapr|kapor|koled|carol|betleh|betlém|nativity|lucia|lucie|barbor|štedr|štědr|oblát|kapustnic|perník|medovník|cukrov|silvest|tri král|tří král|trojkr|epiphany|yule|mistletoe|imel|jmelí|krampus|čert|reindeer|rudolph|kračún|kračun|olov|lodičk|jesličk|gingerbread|mince pie|pudding|cracker|boxing day|weihnacht|sleigh|dedo mráz|děda mráz",
    "extra-harry-potter": r"\| extra-harry-potter$|potter|rowling|hogwarts|rokfort|bradavic|weasley|hermion|dumbledore|voldemort|snape|hagrid|quidditch|famfrpál|metlobal|radcliffe|watson|grint|hbo",
    "extra-animation": r"\| extra-animation$|disney|pixar|dreamworks|ghibli|miyazak|mijazak|anime|pok[eé]mon|grimm|andersen|perrault|dabing|dabova|voice|krtek|krteček|večerníč|looney|simpson|spongebob|wallace|tom a jerry|tom and jerry|animovan|animated|cartoon|kreslen",
    "extra-techno": r"techno|house|rave|club|klub|dj\b|d[žj]ej|synth|syntez|elektron|electron|berghain|tresor|kraftwerk|daft punk|prodigy|moroder|jarre|festival|vinyl|gramof|808|909|303|\| extra-techno$",
}.get(cat, ".")
if lang == "uk":  # live Ukrainian lines are Cyrillic; category keywords in Ukrainian
    KW = {
        "extra-video-games": r"відеоігр|відеогр|\bгра\b|\bгри\b|\bігор\b|консол|nintendo|маріо|тетріс|minecraft|майнкрафт|покемон|playstation|xbox|gta|сталкер|s\.t\.a\.l\.k",
        "extra-harry-potter": r"поттер|ролінґ|роулінг|гоґвортс|хогвартс|квідич|герміон|дамблдор",
        "extra-techno": r"техно|хаус|рейв|клуб|діджей|\bdj\b|синтезатор|електронн|kraftwerk|daft punk|prodigy",
        "extra-dune": r"дюн|герберт|арракіс|вільнев|шаламе|зендея|ціммер",
        "extra-hunger-games": r"голодн|коллінз|кетніс|панем|переспівниц",
        "extra-superheroes": r"месник|marvel|марвел|супергеро|залізна людина|капітан америка|тор\b|галк|стен лі|дауні",
        "extra-christmas": r"різдв|коляд|щедр|кут|микола|вертеп|ялинк|святвеч|дідух|маланк|водохрещ|адвент|санта|новий рік|новорічн",
    }.get(cat, r"\| "+cat+"$")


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


themes = json.loads((RUN / "themes.json").read_text())[cat][lang]
if rnd:
    rows = gen_rows(f"{cat}-{lang}-t{rnd}-*.json")
else:
    rows = []
    for p in sorted(glob.glob(str(RUN / "gen" / f"{cat}-{lang}-*.json"))):
        if re.search(rf"{re.escape(cat)}-{lang}-\d+\.json$", p):
            rows += json.loads(Path(p).read_text())
# rows kept by earlier reviews of this cell (other rounds) count as "already in the set"
kept_before = []
for rp in glob.glob(str(RUN / "reviews" / f"{cat}-{lang}*.json")):
    if rp.endswith(".pass1.json") or Path(rp).stem == cell:
        continue
    keep = set(json.loads(Path(rp).read_text())["keep"])
    kept_before += [q for q in gen_rows(f"{cat}-{lang}-*.json") if q["id"] in keep]
live = [l for l in (RUN / "live" / f"live-{lang}.txt").read_text().splitlines() if re.search(KW, l, re.I)]

SPOILER_RULE = (
    "SPOILER CHECK (founder, emphatic): players use this quiz before watching new films. Drop a row if its question, answer, options "
    "or explanation mention or imply any death, killing, ending, twist, betrayal, secret identity or role reveal, or who wins or survives "
    "a Games, fight or story, in ANY book, film, series or game of the franchise. For Sunrise on the Reaping (in cinemas since 19-20 Nov "
    "2026), Dune: Part Three and Avengers: Doomsday (open 17-18 Dec 2026) and their source books (Sunrise on the Reaping, Dune Messiah), "
    "only facts public before release are allowed: cast names, makers, production, release dates, the premise from official trailers. "
    "Which character a newly cast actor plays in Dune: Part Three or Avengers: Doomsday counts as a spoiler unless the studio announced it "
    "before release AND it reveals nothing about the plot. When in doubt, drop."
)
if cat == "extra-christmas":
    SPOILER_RULE = (
        "CHRISTMAS CATEGORY (founder 2026-12-04: Christmas and Advent customs and traditions): off_category = not about customs, "
        "traditions, symbols, food, carols, saints' days or history of Advent/Christmas/Epiphany, or about Christmas films and TV "
        "fairy tales (another category). Religion only as culture and history, factual and respectful; drop as tone if preachy. "
        "Folk customs must be stated as customs, not as true beliefs. A regional custom must say where it applies; drop as "
        "fact_doubt/verify if the claimed region or country is wrong. The spoiler field stays false here."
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
- tone: cliche everyone knows, boring, preachy, or text that sounds machine-written; for sk/cs also clearly translated rather than native, or Czech/Slovak mixed up; for uk also clearly translated, Russianisms or surzhyk, a name not in the form Ukrainians use, or a question that is not plain and direct (a story before the question).
- may_change: answer can change with time (current records, 'latest', ongoing counts).
- off_category: not about the category.
- spoiler: see SPOILER CHECK below.
- violence: dwells on violence, killing, crime or weapons (video games especially).
- hard_name: the expected spoken answer is a hard invented term (Dune: Kwisatz Haderach, Muad'Dib, Bene Gesserit, Shai-Hulud and the like).
- fact_doubt: you are fairly sure the fact is wrong.
For uk: nothing about the war with Russia, no Russian sources; "extra-christmas" in uk puts Ukrainian customs first.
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
    prompt2 = f"""You verify quiz questions before they reach App Store players (Trubbo voice quiz, category {cat}, language {lang}). You did not write them. Today is 2026-12-15; your own knowledge may predate 2026, so check every recent fact (2025-2026 games, films, casting, sales) on the web, never from memory.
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
