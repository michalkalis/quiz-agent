"""Waves fun6-<lang> (core categories, new subtopics) and fun7-<lang> (extra categories at the 60-row floor), 2026-12-22 afternoon.
Rule = the confirmed fun1 rule + the lessons from the founder's comments on page 49 (LESSONS). Writer: Opus 5.6.
Usage: make_themes6.py"""
import json, re
from pathlib import Path
RUN = Path(__file__).parent
WHO = {"sk": "Slovak", "cs": "Czech", "uk": "Ukrainian", "en": "American or British"}
HOME = {"sk": "Slovakia (and Czechoslovakia)", "cs": "the Czech Republic (and Czechoslovakia)", "uk": "Ukraine", "en": "the USA and the UK"}
BASE = ("FACT CHOICE IS THE WHOLE JOB HERE. Ask only about things an ordinary {who} adult has heard of, and choose a fact where the answer is "
        "either known to most people or can be worked out or guessed with a bit of thought, and where hearing the answer feels good (a small "
        "surprise, a smile, 'of course!'). Reject: record-keeping trivia (exact years, who was first, minor names, numbers nobody remembers), "
        "customs or details of foreign countries that people here never meet, facts only fans or experts know, and facts that are simply dull "
        "even when known. Keep the question plain and direct, one short sentence; add a short context sentence only when the fact needs it. ")
LESSONS = ("Lessons from the founder's review: (1) Use only words, expressions and habits ordinary people in {home} really know. If the fact rests on slang, "
        "a nickname or a saying many adults here have never heard (for example ski-school slang), drop it, however cute it is. (2) Read the question "
        "aloud: every verb and case must be exactly right and natural, nothing odd or forced; a clever but strange sentence is worse than a plain one. "
        "(3) Popular TV, talent and reality shows are fun and NOT niche: who won, who hosts, what the show is about is fine; which series number or how "
        "much money is not. (4) No real crimes, murders, scandals or political affairs, not even through a film or documentary about them. ")
SPREAD = "Aim for about half easy questions (most people at the table answer), the rest medium, hard only if the fact is a real gem. "
EASY = ("ALL QUESTIONS HERE MUST BE EASY: at least 7 of 10 ordinary adults at the table say the right answer at once or after a short think. Do it with the "
        "ANSWER: ask for a thing, person, animal, colour, country or word everybody knows, and let the clue be the playful part. Bad: a surprising fact "
        "nobody could know, an inventor, a hidden reason, a number. But never so obvious that a child yawns: it still has to raise a smile. ")
END = "Better fewer questions than a weak one. The explanation is one or two short plain sentences that say only what the source page says. "
FAN = ("The players chose this category, so they like the subject, but they are casual fans: ask what somebody who saw or played it a few times can know or "
       "work out, never hard-core trivia, crew names, dates or records. ")
# (theme, easy?)
T = {
 "sports": [("Guess the famous athlete of {home} or of the world from one funny true clue", 1), ("What a referee, a goalkeeper, a ball boy or a coach does and may not do", 0),
  ("Winter on TV: ski jumping, biathlon, figure skating, bobsleigh, curling", 0), ("Ice hockey for people who only watch the world championship", 1),
  ("Summer sports by the water: swimming, rowing, surfing, diving, beach volleyball", 0), ("Athletics: running, jumping and throwing, what everybody knows from school and TV", 1),
  ("Martial arts and boxing: belts, bows, gloves, rings", 0), ("What athletes wear and why it looks funny", 1), ("Sports films everybody has seen and the sport in them", 1),
  ("Trophies, medals and odd prizes winners take home", 0), ("Mascots, songs and chants of big sports events", 0), ("Famous sports couples, siblings and families everybody knows", 0),
  ("Golf, tennis and horse riding: words and habits everybody has heard", 0), ("Which sport uses this thing? A net, a stone, a broom, a horse, chalk", 1),
  ("Gym, yoga and running: things everybody who tried them knows", 1), ("Famous mishaps and lucky moments in sport that made people laugh", 0),
  ("Motor racing for people who only see it in the news", 0), ("Sports words we use in everyday speech and which sport they come from", 0)],
 "geography-world": [("Guess the country from the food, animal and music everybody links with it", 1), ("Cities with a nickname, a tower, a bridge or canals everybody knows", 1),
  ("Islands: which country they belong to, what they are famous for", 0), ("Shapes on the map: a boot, a tiny state, a long thin country", 1), ("What a tourist must bring home from which country", 0),
  ("Where is it hot, where is it dark in winter, where does it never rain", 0), ("Europe for people who travel by car: borders, seas, mountains, motorways", 0),
  ("World wonders and buildings: which city do they stand in", 1), ("Animals you can meet only in one part of the world", 0), ("Castles, caves, spas and lakes of {home}", 0),
  ("Rivers and the cities they flow through", 1), ("Regions, towns and dialects of {home}: jokes and clichés everybody knows (kind ones)", 0), ("Mountains and volcanoes from films, news and holidays", 0),
  ("Languages, greetings and thank-yous tourists know", 1), ("Which is further north, bigger or older: places everybody knows, with a surprising answer", 0), ("Seas and oceans: salt, colours, names, sharks", 0),
  ("Countries that no longer exist or changed their name", 0), ("Money, postage stamps, car plates and internet endings of countries", 0)],
 "history": [("Kings, queens and emperors everybody knows from school and films", 1), ("Everyday life of our grandparents: washing, shopping, telephones, school", 1), ("Ancient Egypt: pyramids, mummies, cats, Cleopatra", 1),
  ("Ancient Rome and Greece: gladiators, togas, baths, the first Olympics", 0), ("Knights and castles: armour, moats, dungeons, tournaments", 1), ("Inventions everybody uses and the funny story behind them", 0),
  ("Explorers and voyages: Columbus, Magellan, the Moon, the poles", 0), ("{home}: legends, rulers and events everybody knows from school", 0), ("{home}: the 1960s to 1990s as people remember them, things, shops, holidays, TV (no politics)", 1),
  ("Fashion through the ages: wigs, corsets, high heels, jeans, moustaches", 0), ("Vikings, pirates and cowboys: what is true and what only films say", 0), ("Myths about history many people still believe", 0),
  ("Famous painters, composers and scientists as people: habits, animals, jokes", 0), ("How people lived without it: fridge, toilet paper, electricity, glasses, forks", 0), ("Famous ships, trains, cars and planes of the past", 0),
  ("Famous sayings and who said them or where they come from", 0), ("Which came first? Two well-known things, a surprising answer", 0), ("Toys, games and holidays of the past", 1)],
 "science-nature": [("Animals everybody knows and the one odd thing they do", 1), ("Your body: hiccups, sneezing, goosebumps, yawning, teeth", 1), ("Pets: dogs and cats, what their behaviour means", 1),
  ("Weather: lightning, rainbow, snow, fog, wind", 1), ("Space for everybody: the Moon, the Sun, planets, astronauts' daily life", 0), ("The forest at home: mushrooms, trees, birds, deer, hedgehogs", 1),
  ("The sea: whales, octopuses, sharks, jellyfish", 0), ("Insects: bees, ants, mosquitoes, butterflies, ladybirds", 0), ("Science in the kitchen and bathroom: ice, soap, bubbles, magnets, mirrors", 0),
  ("Which animal is it? Guess a well-known animal from one playful clue", 1), ("Babies of animals, their names, how parents carry and feed them", 1), ("Who is faster, heavier, sleeps longer, lives longer: well-known animals", 0),
  ("Technology everybody carries: phone, battery, wifi, GPS, camera", 0), ("Dinosaurs, mammoths and other animals that are gone", 0), ("Plants with a trick: cactus, sunflower, bamboo, nettle, dandelion", 0),
  ("Health myths and truths everybody argues about: carrots and eyes, coffee, cold and wet hair", 0), ("Animals on the farm and in the zoo", 1), ("Colours, smells and sounds in nature: why flamingos are pink and the like", 0)],
 "movies-music": [("Musicals and films with songs everybody knows", 1), ("Christmas and holiday films that run on TV every year", 1), ("Famous robots, aliens, monsters and ghosts from films", 1), ("Bands and singers: famous looks, glasses, hats, gloves, make-up", 1),
  ("Comedies everybody has laughed at, {home} included (never the ending)", 0), ("Songs about cities, cars, rain, love and food", 0), ("Film music everybody recognises after three notes", 0), ("Couples, friends and duos from films and series", 1),
  ("Film homes, hotels, ships and schools everybody would recognise", 0), ("Famous pets and animals of film and TV", 1), ("Old hits from weddings and parties of {home}", 0), ("Fairy tale films of {home} and of the world", 1),
  ("Jobs of famous film and series characters", 0), ("Dances and dance hits everybody has tried", 0), ("Voices, dubbing and stunts: how famous scenes were made", 0), ("Composers and classical tunes people know from adverts and films", 0)],
 "food-everyday": [("Breakfasts, lunches and snacks: what goes on it, what goes in it", 1), ("Festive tables of {home}: Easter, Christmas, weddings", 1), ("Things in a car, a handbag and a toolbox", 1), ("Clothes, buttons, pockets, zips, shoes: why they are like that", 0),
  ("Supermarket: what is really inside popular products", 0), ("Ice cream, cakes and chocolate: names and shapes", 0), ("Pasta, bread, cheese: shapes, holes and names", 0), ("Spicy, sour, bitter: what makes food taste so", 0),
  ("Superstitions and etiquette everybody knows: umbrellas, mirrors, salt, toasts", 1), ("Toys, board games and playing cards at home", 1), ("Household helpers: vacuum cleaner, dishwasher, iron, microwave", 0), ("Grandma's kitchen in {home}: dishes, tricks, tools", 0),
  ("Phones, emoji, texts and passwords in everyday life", 0), ("Restaurants and fast food: menus, waiters, tips, chopsticks", 0), ("Garden, balcony and picnic: what grows, what bites, what burns", 1), ("Colours, signs and symbols we see every day: traffic lights, recycling, washing labels", 1)],
 "entertainment": [("Talent, dance and reality shows people in {home} watch or watched: what happens in them, hosts, winners everybody remembers", 0), ("TV game shows of {home} and the world: lifelines, wheels, letters, buzzers", 1), ("Famous YouTubers, streamers and internet memes even parents have heard of", 0),
  ("Video games everybody has seen somebody play: Mario, Tetris, The Sims, Minecraft, Pac-Man", 1), ("Books everybody knows even without reading them: heroes, places, first ideas", 1), ("Comics and cartoon heroes from childhood in {home}", 1),
  ("Celebrities: stage names, hobbies, businesses, famous friendships (kind, no gossip about illness or divorce)", 0), ("Board games, card games and escape rooms", 1), ("Magic tricks, circus, theatre and stand-up", 0), ("Social networks and apps: icons, names, habits", 0),
  ("Series everybody is talking about: setting, premise, famous props (never a twist)", 0), ("Amusement parks, festivals and concerts", 0), ("Toys that became films and films that became toys", 1), ("Famous museums, paintings and statues everybody can picture", 1),
  ("TV and radio of childhood in {home}: bedtime stories, presenters, jingles", 0), ("World-famous characters and the actor or author behind them", 0)]}
X = {
 "extra-football": [("World Cup and Euro moments everybody remembers", 0), ("Ronaldo, Messi, Mbappé, Haaland: what a casual fan knows", 1), ("Big clubs: colours, crests, nicknames, stadiums", 0), ("Rules everybody argues about at the pub: offside, penalties, VAR, cards", 1), ("Legends: Pelé, Maradona, Zidane, Beckham", 0), ("Football of {home}: famous players, clubs, big matches", 0), ("Fans, songs, goal celebrations and superstitions", 1), ("Which player, club or country is it? One plain clue", 1)],
 "extra-winter-sports": [("Skiing and snowboarding for people who go once a year: slopes, lifts, gear, colours", 1), ("Winter Olympics: sports, mascots, famous moments", 0), ("Ice hockey: rules, gear, famous players", 1), ("Biathlon, ski jumping and cross-country as seen on TV", 0), ("Figure skating and speed skating", 0), ("Winter sports stars of {home} and the world", 0), ("Curling, bobsleigh, luge and skeleton", 0), ("Which winter sport is it? One plain clue", 1)],
 "extra-pokemon": [("Pikachu, Charizard, Squirtle and the ones everybody knows: looks, types, tricks", 1), ("Pokémon GO: how people play it outside", 1), ("Ash, Team Rocket and the cartoon", 0), ("Pokémon named after animals, food and things: guess what is inside the name or look", 1), ("Cards: trading, holo, packs, what a casual collector knows", 0), ("Starters, evolutions and types in plain logic: fire, water, grass", 1), ("Poké Balls, gyms, badges and catching", 1), ("Which Pokémon is it? One plain clue about a famous one", 1)],
 "extra-myths": [("Gods of Olympus: what each one rules and carries", 1), ("Monsters: Medusa, Minotaur, Cyclops, Cerberus, Hydra", 1), ("Heroes: Heracles, Perseus, Theseus, Achilles, Odysseus", 0), ("Words we use every day that come from Greek myths: Achilles heel, narcissist, echo, panic", 0), ("Myths in brands, logos, films, planets and stars", 0), ("Animals and plants in myths: Pegasus, owl, peacock, laurel, pomegranate", 0), ("Love stories, tricks and punishments: Trojan horse, Midas, Sisyphus, Icarus", 1), ("Which god, hero or monster is it? One plain clue", 1)]}
CELLS = {"sk": {"geography-world": 18, "sports": 18, "history": 18, "science-nature": 15, "movies-music": 12, "food-everyday": 10, "entertainment": 8},
         "cs": {"sports": 18, "entertainment": 14, "science-nature": 13, "geography-world": 12, "food-everyday": 11, "movies-music": 9, "history": 5},
         "uk": {"entertainment": 13, "science-nature": 12, "geography-world": 11, "movies-music": 9, "history": 9},
         "en": {"geography-world": 11, "history": 11, "science-nature": 8, "food-everyday": 6, "entertainment": 6}}
def used(l, cat):
    live = [x.rsplit(" | ", 2) for x in (RUN / "live" / f"live-{l}.txt").read_text().splitlines() if x.count(" | ") >= 2]
    return "Answers already used in this category (do not ask for them again): " + "; ".join(sorted({re.sub(r'^"|"$', "", a) for _, a, c in live if c == cat and len(a) < 32
            and not re.match(r'"?(true|false|pravda|nepravda|правда|неправда)', a, re.I)})) + "."
def build(wave, l, cells, themes, fan=""):
    per = []
    for cat, n in cells.items():
        u = used(l, cat); per.append([{"category": cat, "level": "allEasy" if e else "spread", "theme": t.format(home=HOME[l]), "mcq": i % 4 == 2, "n": 4,
              "rule": BASE.format(who=WHO[l]) + LESSONS.format(home=HOME[l]) + (EASY if e else SPREAD) + END + fan + u} for i, (t, e) in enumerate(themes[cat][:n])])
    out = [c[i] for i in range(max(map(len, per))) for c in per if i < len(c)]
    (RUN / f"themes-{wave}-{l}.json").write_text(json.dumps({"themes": out}, ensure_ascii=False, indent=1)); print(wave, l, len(out), "longest rule", max(len(t["rule"]) for t in out))
for l in CELLS:
    build("fun6", l, CELLS[l], T); build("fun7", l, {k: 8 for k in X}, X, FAN)
