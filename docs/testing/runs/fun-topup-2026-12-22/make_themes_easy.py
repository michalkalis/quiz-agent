"""Wave fun4-<lang>: easy fun questions. Blind rating of fun2 gave only 13-19 % easy; founder 12-18 wants about half easy."""
import glob, json, re
from pathlib import Path
from make_themes import RULE, WHO, HOME
RUN = Path(__file__).parent
EASY = ("ALL QUESTIONS HERE MUST BE EASY: at least 7 of 10 ordinary adults at the table, not quiz fans, say the right answer at once or after "
        "a short think. This replaces the half-easy share above. Do it with the ANSWER: ask for a thing, person, animal, colour, country or "
        "word everybody knows, and let the clue be the playful part, so the table shouts the answer together. Good patterns: a famous thing "
        "described by one funny true clue; which of two or three well-known things is bigger, older, faster; true or false about a common "
        "belief most people get right; what happens in a famous scene, song or habit everybody has seen. Bad: a surprising fact nobody could "
        "know, a brand's inventor, a hidden reason, a number. But never so obvious that a child yawns: it still has to raise a smile. "
        "Examples of the right level: Which part of the body do rugby players stick out in the haka? (tongue) What does a footballer who "
        "puts the ball under his shirt after a goal announce? (a baby) Which vegetable does Shrek compare ogres to? (onion) ")
T = {
 "sports": ["What you see on TV in every match: football, tennis, ice hockey, boxing", "Guess the sport from one funny true clue",
   "Guess the world-famous sports star from one plain clue", "The Olympics as everybody knows them, summer and winter",
   "Sport we all did at school or on holiday: swimming, skiing, cycling, table tennis, skipping", "Which is bigger, faster, heavier: balls, fields, animals and athletes",
   "Sport in famous films, cartoons and songs", "Sport and famous athletes of {home} that everybody knows", "Gestures, habits and things fans do in the stands",
   "Animals in sport: horses, dogs, bulls, pigeons"],
 "movies-music": ["Guess the famous film from one playful clue", "Guess the famous film or cartoon character from one playful clue", "Animated films everybody has seen",
   "Lines and scenes from films and series everybody quotes, {home} included (never the ending or a twist)", "Songs everybody can sing: what they are about, what comes next",
   "Guess the musical instrument from one plain clue", "Guess the world-famous singer or band from one plain clue", "Songs, singers and films of {home} everybody knows",
   "Things and vehicles from famous films: cars, hats, swords, rings", "Animals in films, series and songs"],
 "food-everyday": ["Guess the food or drink from one playful clue", "What is it made from: foods everybody has at home", "Things in every kitchen and bathroom and what they are for",
   "Which came from which country: dishes everybody orders", "Fruit and vegetables: colours, seeds, peel, trees", "Cooking mistakes and kitchen habits everybody knows",
   "Sweets and snacks everybody has eaten", "Food and dishes of {home}", "Everyday sayings, clothes, money, phones and household things", "Drinks: coffee, tea, beer, wine, milk, water"],
 "geography-world": ["Guess the country from one playful clue", "Guess the city from its most famous sight", "Flags everybody can picture", "Which is bigger, longer, higher, colder: well-known places",
   "Seas, islands and holidays everybody dreams about", "Animals and the countries they stand for", "Food, dances and habits that give a country away",
   "{home}: places everybody has visited or seen on a postcard", "Continents, poles, equator, deserts: the basics with a twist", "Famous landmarks: what stands where, what it looks like"]}
CELLS = {"sk": ("sports", "movies-music", "food-everyday"), "cs": ("sports", "movies-music", "food-everyday"),
         "en": ("geography-world", "sports", "food-everyday", "movies-music"), "uk": ("sports", "food-everyday")}
if __name__ == "__main__":
  for l, cells in CELLS.items():
    live = [x.rsplit(" | ", 2) for x in (RUN / "live" / f"live-{l}.txt").read_text().splitlines() if x.count(" | ") >= 2]
    gate = json.loads((RUN / "judge" / f"gate-fun2-{l}.json").read_text()) if (RUN / "judge" / f"gate-fun2-{l}.json").exists() else {}
    for f in glob.glob(str(RUN / "gen" / f"fun2-{l}-*.json")):
        if re.search(r"-\d+\.json$", f): live += [("", q["correct_answer"], q["category"]) for q in json.loads(Path(f).read_text())]
    per = []
    for cat in cells:
        ans = sorted({re.sub(r'^"|"$', "", a) for _, a, c in live if c == cat and len(a) < 32 and not re.match(r'"?(true|false|pravda|nepravda|правда|неправда)', a, re.I)})
        rule = RULE.format(who=WHO[l]) + EASY + "Answers already used in this category (do not ask for them again): " + "; ".join(ans) + "."
        per.append([{"category": cat, "level": "allEasy", "theme": t.format(home=HOME[l]), "mcq": i % 4 == 3, "n": 4, "rule": rule} for i, t in enumerate(T[cat])])
    out = [c[i] for i in range(max(map(len, per))) for c in per if i < len(c)]
    (RUN / f"themes-fun4-{l}.json").write_text(json.dumps({"themes": out}, ensure_ascii=False, indent=1)); print(l, len(out))
