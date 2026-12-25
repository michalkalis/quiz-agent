"""Themes for wave fun2-<lang>: the cells with the fewest fun questions (matrix.py, 2026-12-22), founder-confirmed fact rule.
The answers already live in the category are listed in the rule so the writer does not repeat them."""
import json, re
from pathlib import Path
RUN = Path(__file__).parent
WHO = {"sk": "Slovak", "cs": "Czech", "uk": "Ukrainian", "en": "American or British"}
HOME = {"sk": "Slovakia (and Czechoslovakia)", "cs": "the Czech Republic (and Czechoslovakia)", "uk": "Ukraine", "en": "the USA and the UK"}
RULE = ("FACT CHOICE IS THE WHOLE JOB HERE. Ask only about things an ordinary {who} adult has heard of, and choose a fact where the answer is "
        "either known to most people or can be worked out or guessed with a bit of thought, and where hearing the answer feels good (a small "
        "surprise, a smile, 'of course!'). Reject: record-keeping trivia (exact years, who was first, minor names, numbers nobody remembers), "
        "customs or details of foreign countries that people here never meet, facts only fans or experts know, and facts that are simply dull "
        "even when known. Keep the question plain and direct, one short sentence; add a short context sentence only when the fact needs it. "
        "Aim for about half easy questions (most people at the table answer), the rest medium, hard only if the fact is a real gem. Better "
        "fewer questions than a weak one. The explanation is one or two short plain sentences that say only what the source page says. ")
T = {
 "sports": [
  ("Rules everybody has seen on TV: football, tennis, ice hockey, basketball, volleyball (cards, scoring, players, whistles)", 1),
  ("Why sports equipment looks the way it does: balls, shoes, rackets, helmets, skis, swimsuits", 0),
  ("World-famous sports stars even non-fans know: what they are famous for, nicknames, what else they did", 0),
  ("The Olympics everybody remembers: rings, torch, medals, mascots, opening ceremonies, famous moments", 1),
  ("Football for people who do not watch football: World Cup, famous clubs, shirts, trophies, legends", 0),
  ("Funny and odd sports and competitions that really exist, and funny moments in sport", 0),
  ("Sport in films, songs, cartoons and games everybody knows", 0),
  ("Sports heroes and big sports moments of {home} that everybody remembers", 1),
  ("Sports people do themselves: skiing, swimming, cycling, running, bowling, hiking, gym", 0),
  ("Big races and yearly events everybody has heard of: Formula 1, Tour de France, city marathons, Wimbledon", 0),
  ("Pub and table games: darts, billiards, chess, cards, table football, table tennis", 0),
  ("How popular sports and sports words got their names", 1),
  ("Traditions, gestures and superstitions in sport: champagne, haka, swapping shirts, lucky habits", 0),
  ("Which sport is it? Guess a well-known sport from one plain clue", 0)],
 "geography-world": [
  ("Flags everybody has seen: colours, symbols, what is on them", 1),
  ("Capitals and big cities most people know, and the ones people often get wrong", 0),
  ("Holiday islands, beaches and seas people travel to", 0),
  ("Famous rivers, lakes and waterfalls", 0),
  ("Mountains, volcanoes and deserts everybody has heard of", 0),
  ("Landmarks everybody recognises: what they were built for, what is odd about them", 0),
  ("Neighbours and borders: which country lies next to which, countries inside countries", 1),
  ("{home}: places, towns, rivers and mountains everybody knows from school or trips", 0),
  ("Languages and money in countries people visit", 0),
  ("The biggest, smallest, coldest and hottest places people can guess", 1),
  ("Travel facts: driving on the left, time zones, airports, trains, bridges and tunnels", 0),
  ("How well-known countries and cities got their names and nicknames", 0),
  ("Animals and plants that belong to one country or continent", 0),
  ("Which country is it? Guess a well-known country from one plain clue", 0)],
 "food-everyday": [
  ("Fruit and vegetables from the shop: where they come from, what they really are", 0),
  ("Sweets, chocolate, ice cream and cakes everybody knows", 0),
  ("Coffee, tea, beer, wine and soft drinks", 1),
  ("Dishes of {home} everybody has eaten", 0),
  ("World dishes everybody orders: pizza, sushi, burgers, pasta, curry", 0),
  ("What happens in the kitchen: why onions make you cry, why bread rises, eggs, milk, salt", 0),
  ("Everyday things at home and in a bag and the clever reason they look the way they do", 1),
  ("Famous brands and fast food chains: logos, names, first products", 0),
  ("Spices, cheese, honey, nuts and oils: what they are made of", 0),
  ("Which food is it? Guess a well-known food from one plain clue", 0)],
 "movies-music": [
  ("Hit films everybody has seen: famous characters, props, places (never the ending or a twist)", 0),
  ("Animated films for the whole family: characters, sidekicks, songs", 0),
  ("World music stars everybody knows: stage names, nicknames, biggest hits", 1),
  ("Films and series of {home} that everybody quotes (never the ending or a twist)", 0),
  ("Songs and singers of {home} that everybody can sing along to", 0),
  ("Musical instruments: how they work, which one it is", 0),
  ("Famous actors and the roles everybody links them with", 1),
  ("Behind the scenes of famous films: tricks, costumes, sounds, animals", 0),
  ("Popular TV series and shows everybody has heard of (never a twist)", 0),
  ("Which song, film or band is it? Guess a very well-known one from one plain clue", 0)]}
CELLS = {"sk": {"sports": 14, "movies-music": 10, "food-everyday": 8, "geography-world": 6},
         "cs": {"sports": 14, "food-everyday": 8, "movies-music": 9, "geography-world": 5},
         "en": {"geography-world": 14, "food-everyday": 10, "sports": 14, "movies-music": 8},
         "uk": {"sports": 12, "food-everyday": 8, "geography-world": 8}}
for l, cells in CELLS.items():
    live = [x.rsplit(" | ", 2) for x in (RUN / "live" / f"live-{l}.txt").read_text().splitlines() if x.count(" | ") >= 2]
    per = []
    for cat, n in cells.items():
        ans = sorted({re.sub(r'^"|"$', "", a) for _, a, c in live if c == cat and len(a) < 32 and not re.match(r'"?(true|false|pravda|nepravda|правда|неправда)', a, re.I)})
        rule = RULE.format(who=WHO[l]) + "Answers already used in this category (do not ask for them again): " + "; ".join(ans) + "."
        per.append([{"category": cat, "level": "spread", "theme": t.format(home=HOME[l]), "mcq": bool(m), "n": 4, "rule": rule} for t, m in T[cat][:n]])
    out = [c[i] for i in range(max(map(len, per))) for c in per if i < len(c)]   # thinnest cells first, interleaved
    (RUN / f"themes-fun2-{l}.json").write_text(json.dumps({"themes": out}, ensure_ascii=False, indent=1))
    print(l, len(out), "rule chars", {t["category"]: len(t["rule"]) for t in out})
