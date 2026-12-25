"""Wave fun3-uk: Ukrainian extra categories hidden from players because they hold under 60 approved rows (12-22: superheroes
35, techno 45, dune 55, christmas 59). Same confirmed fact rule, for casual fans of the subject."""
import json, re
from pathlib import Path
from make_themes import RULE
RUN = Path(__file__).parent
FAN = ("The players chose this category, so they like the subject, but they are casual fans: ask what somebody who saw the films or "
       "heard the music once can know or work out, never hard-core trivia, crew names, dates or records. ")
SPOIL = "Never an ending, death, twist or who wins. "
T = {"extra-superheroes": [
  "Superhero logos, colours and costumes everybody recognises", "What gave the famous heroes their powers: Spider-Man, Hulk, Captain America, Superman, Flash",
  "Secret identities and day jobs of the famous heroes", "Weapons, gadgets and vehicles of heroes: hammer, shield, Batmobile, web shooters",
  "Weaknesses and funny limits of superheroes", "Cities and home worlds of the heroes: Gotham, Metropolis, Asgard, Wakanda",
  "Actors and the heroes they play", "Batman and his world for people who saw one film", "Spider-Man for people who saw one film",
  "Iron Man, Thor and Hulk for people who saw one film", "Heroes in animated films: The Incredibles, Spider-Verse, Megamind, Big Hero 6",
  "Animals, plants and real science behind heroes: spiders, bats, ants, magnets", "Famous villains and their looks: Joker, Loki, Magneto, Catwoman (never their fate)",
  "Which hero is it? Guess a famous hero from one plain clue"],
 "extra-techno": [
  "DJ gear and studio machines in plain words: turntables, headphones, mixer, vinyl, synthesizer", "World stars of electronic music everybody has heard: Daft Punk, The Prodigy, Avicii, David Guetta, Moby",
  "Dance hits of the 90s and 2000s everybody has danced to", "Festivals and clubs everybody has heard of: Tomorrowland, Love Parade, Ibiza, Berghain",
  "What happens on a dance floor: tempo and heartbeat, bass, drop, lights, ear plugs", "Electronic music in films, games and adverts everybody knows",
  "Words of club life and where they come from: disc jockey, house, rave, remix, sample", "Which act or song is it? Guess a very famous electronic one from one plain clue"],
 "extra-dune": ["The world of Dune in plain words for people who saw one film: sand, water, worms, spice, suits", "Actors of the Dune films and their other famous roles",
  "How the Dune films were made: deserts, sounds, costumes, props", "Which character or thing from Dune is it? Guess from one plain clue"],
 "extra-christmas": ["Ukrainian Christmas and New Year at home: dishes, carols, gifts, decorations everybody knows", "Christmas things known all over the world: tree, Santa, songs, sweets, films"]}
live = [x.rsplit(" | ", 2) for x in (RUN / "live" / "live-uk.txt").read_text().splitlines() if x.count(" | ") >= 2]
per = []
for cat, themes in T.items():
    ans = sorted({a for _, a, c in live if c == cat and len(a) < 32})
    rule = RULE.format(who="Ukrainian") + FAN + (SPOIL if cat != "extra-christmas" else "") + "Answers already used in this category (do not ask for them again): " + "; ".join(ans) + "."
    per.append([{"category": cat, "level": "spread", "theme": t, "mcq": i % 4 == 1, "n": 4, "rule": rule} for i, t in enumerate(themes)])
out = [c[i] for i in range(max(map(len, per))) for c in per if i < len(c)]
(RUN / "themes-fun3-uk.json").write_text(json.dumps({"themes": out}, ensure_ascii=False, indent=1)); print(len(out))
