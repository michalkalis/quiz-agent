"""Build the generation prompt for one theme of one cell (#242 top-up 2026-12-08: Harry Potter, Animation; copied from the Christmas run).
Usage: prompt.py <cat> <lang> <theme-index 1..> [round]   -> prints the prompt.
Cross-theme awareness: lists the cell's other subtopics and every question already
generated in this cell (all earlier gen files, any round) as an avoid list; superheroes
also avoids what is live in extra-superheroes."""
import glob
import json
import sys
from pathlib import Path

RUN = Path(__file__).parent
cat, lang, idx = sys.argv[1], sys.argv[2], int(sys.argv[3])
rnd = sys.argv[4] if len(sys.argv) > 4 else ""
themes = json.loads((RUN / "themes.json").read_text())[cat][lang]
facts = json.loads((RUN / "facts.json").read_text()).get(cat, "")
theme = themes[idx - 1]

AUD = {
    "sk": "Adults who live in Slovakia and play in Slovak. Write natively for Slovak players (not a translation), use local angles where natural (Slovak dubbing, titles as Slovaks know them, Slovak TV). Use official Slovak titles and names only when you are sure they exist; otherwise the name Slovaks actually use.",
    "cs": "Adults who live in the Czech Republic and play in Czech. Write natively for Czech players (not a translation), use local angles where natural (Czech dubbing, titles as Czechs know them, Czech TV). Use official Czech titles and names only when you are sure they exist; otherwise the name Czechs actually use.",
    "en": "Adults in English-speaking countries and international players who play in English.",
    "uk": "Adults and families who live in Ukraine or come from Ukraine and play in Ukrainian. Write natively in natural modern Ukrainian (not a translation, no Russianisms), use local angles where natural (Ukrainian dubbing, titles and names as Ukrainians know them from Ukrainian editions and cinemas). Use official Ukrainian titles and names only when you are sure they exist; otherwise the name Ukrainians actually use. Never use Russian sources. Nothing about the war. Keep questions plain and direct: mostly one short sentence. (Ignore any mix; all easy.) Mix the levels honestly: about 40% easy (a fact most adults have heard of), 45% medium, 15% hard, and label each question's difficulty by how many ordinary adult players would answer it, not by how obscure the topic sounds.",
}[lang]
RULES = (
    "General-knowledge quiz for ordinary adults and families in a car, played by voice. Each question must have one short unambiguous "
    "answer that can be given by voice (a name, a word, a number); no lists, no spelling-dependent answers. Roughly 25% multiple "
    "choice (3 options), the rest open. Only facts that do not change over time; no current news, no politics, no wars. Every question "
    "needs a source_url that states the fact (Wikipedia first, then official or authoritative sites). "
    "EVERY QUESTION MUST BE GENUINELY EASY (founder 2026-12-15): at least 6 of 10 ordinary Ukrainian adults, not quiz fans, must be able "
    "to say the answer at once. That means famous people, places, works and school-level facts asked directly: no exact years, no "
    "numbers beyond the everyday ones, no second-most or lesser-known names, no trick wording, no niche details about a famous thing. "
    "Easy must still be pleasant: pick facts people are glad to know, vary the angle, do not give the answer away inside the question. "
    "Label every question difficulty easy. "
)
SPOIL = (
    "NO SPOILERS (founder, emphatic): players use this quiz before watching new films. In the question, the answer, the options and "
    "the explanation, never mention any death, killing, ending, twist, betrayal, secret identity reveal, or who wins or survives a Games, "
    "a fight or a story, for any book, film, series or game. For Sunrise on the Reaping (in cinemas now), Dune: Part Three and Avengers: "
    "Doomsday (both open 17 December 2026) and the books they adapt, use only facts public before the film's release: cast, makers, "
    "production, release dates, the premise shown in official trailers. Recent facts (2025 and 2026) must come from a web page you checked, "
    "never from memory."
)
EXTRA = {
    "extra-video-games": "Grand Theft Auto leads this category. Nothing dwelling on violence, crime or weapons: ask about makers, cities, music, records, history, design and curiosities.",
    "extra-hunger-games": "The world, characters, books, films, actors and how they were made. It is a death-game story: keep every question on the world, the people who made it and the making of the films, never on killings.",
    "extra-dune": "Answers must be easy to say aloud: the expected spoken answer must not be a hard invented Dune term (no Kwisatz Haderach, Muad'Dib, Bene Gesserit, Shai-Hulud, Chakobsa as answers); prefer real people, places, everyday words, numbers and simple names like Paul or Arrakis.",
    "extra-fairy-tales": "Classic Czech and Slovak film fairy tales shown on TV at Christmas: actors, filming locations, songs, makers, behind-the-scenes trivia. Real titles, names and places.",
    "extra-superheroes": "Use real names and titles. Every question must be about the Avengers films, their comics roots, their cast and makers, or Avengers: Doomsday as announced before release.",
    "extra-christmas": "Founder's category: Christmas and Advent customs and traditions. Customs, symbols, food, carols, saints' days, history and how the season is kept in different places. Religion only as culture and history, factual and respectful, never preaching. Not about Christmas films or TV fairy tales (another category covers them), not about shops or prices. When a custom differs by region or country, say where it applies.",
    "extra-harry-potter": "Harry Potter is named openly, as the books and films. The HBO series: only facts announced by HBO, checked on a web page.",
    "extra-animation": "Cartoons and animated films for everyone, real titles and names. Not Czech and Slovak live-action film fairy tales and not Christmas films (other categories cover them).",
    "extra-techno": "Founder: rather interesting tidbits than plain facts. Surprising stories and curiosities a casual listener enjoys, not dates, catalogue numbers or label names. Stay inside electronic and club music.",
}.get(cat, "")

others = [t for i, t in enumerate(themes, 1) if i != idx]
prior = []
for p in sorted(glob.glob(str(RUN / "gen" / f"{cat}-{lang}-*.json"))):
    if p.endswith(".usage.json"):
        continue
    try:
        prior += json.loads(Path(p).read_text())
    except Exception:
        pass
avoid = [f"{q['question'][:90]} -> {q['correct_answer']}" for q in prior]
if True:
    live = (RUN / "live" / f"live-{lang}.txt").read_text().splitlines()
    avoid += [f"{l.rsplit(' | ', 2)[0][:90]} -> {l.rsplit(' | ', 2)[1]}" for l in live if l.endswith(f"| {cat}")]

if cat == "extra-christmas":
    import re
    UKAUD = AUD
    AUD = {"sk": "Adults who live in Slovakia and play in Slovak. Write natively for Slovak players (not a translation), with Slovak customs and names as Slovaks know them.",
           "cs": "Adults who live in the Czech Republic and play in Czech. Write natively for Czech players (not a translation), with Czech customs and names as Czechs know them.",
           "en": "Adults in English-speaking countries and international players who play in English.",
           "uk": UKAUD + " Ukrainian customs and names as Ukrainians know them come first; customs of other countries second."}[lang]
    RULES = RULES.replace("for a casual fan (film viewer, reader or gamer), not an expert", "for a casual player, not an expert")
    SPOIL = "Recent facts (2025 and 2026) must come from a web page you checked, never from memory. Folk customs: state them as customs ('it is said', 'tradition holds'), never as true beliefs."
    KW = r"vianoc|vianoč|vánoc|vánoč|christmas|xmas|advent|mikul|nicholas|santa|ježiš|ježíš|stromč|stromeč|kapr|kapor|koled|carol|betleh|betlém|nativity|lucia|lucie|barbor|štedr|štědr|oblát|kapustnic|perník|medovník|cukrov|silvest|tri král|tří král|trojkr|epiphany|yule|mistletoe|imel|jmelí|krampus|čert|reindeer|rudolph|kračún|kračun|olov|lodičk|jesličk|gingerbread|mince pie|pudding|cracker|boxing day|weihnacht|sleigh|dedo mráz|děda mráz|різдв|коляд|щедр|кут|микола|вертеп|ялинк|святвеч|дідух|маланк|водохрещ"
    live = (RUN / "live" / f"live-{lang}.txt").read_text().splitlines()
    avoid += [f"{l.rsplit(' | ', 2)[0][:90]} -> {l.rsplit(' | ', 2)[1]}" for l in live if re.search(KW, l, re.I)]
parts = [AUD, RULES, SPOIL, EXTRA]
if facts:
    parts.append("Verified facts you may rely on: " + facts)
parts.append("This category is generated in separate subtopics; the others are: " + " || ".join(others)
             + ". Stay strictly inside YOUR subtopic and never ask what another subtopic covers.")
parts.append("Your subtopic: " + theme)
if avoid:
    parts.append("Already asked in this category, do NOT ask about the same facts or give the same answers: " + " | ".join(avoid))
print(" ".join(parts))
