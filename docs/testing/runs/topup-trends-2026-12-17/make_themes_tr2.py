"""Wave tr2 (2026-12-17, founder: all four candidate categories go live): second round for extra-winter-sports,
extra-football, extra-myths, extra-pokemon so each language clears the 60-question minimum after the import gates.
New subthemes only; the reviewers compare with the rows kept from tr1. 3 questions per theme, same themes in every
language. Writes themes-tr2-<lang>.json. Usage: python3 make_themes_tr2.py"""
import json
from pathlib import Path
import make_themes_tr1 as t1  # reuses the rule texts (also rewrites the tr1 theme files identically)

C = {
"extra-winter-sports": ("", [
 "NHL trophies and awards: the Hart, Art Ross, Vezina, Norris, Calder and Conn Smythe trophies",
 "Famous hockey numbers and nicknames: 99, 66, 68, 87, the Great One, Mr. Hockey, the Dominator",
 "Hockey words and odd rules: hat-trick, power play, empty net, the shootout, the Gordie Howe hat-trick",
 "Winter Olympic host cities: Lillehammer, Calgary, Sapporo, Innsbruck, Salt Lake City, Vancouver, Pyeongchang",
 "Ski jumping legends and hills: Matti Nykanen, Simon Ammann, Kamil Stoch, Planica, Holmenkollen",
 "Biathlon World Cup places: Oberhof, Antholz, Ruhpolding, Nove Mesto, Pokljuka, Holmenkollen",
 "Alpine skiing classics: Soelden, Adelboden, Cortina, Bormio, Val d'Isere, Are",
 "Figure skating legends and their music: Katarina Witt, Nathan Chen, Sonja Henie, Bolero, the kiss and cry",
 "Speed on snow and ice: speed skiing records, luge and bobsleigh speeds, downhill top speeds",
 "The Alps for skiers: Mont Blanc, the Matterhorn, the Dolomites, Zermatt, St. Moritz, Chamonix",
 "Winter sports gear: ski edges and wax, the hockey stick, skate blades, helmets, biathlon rifles",
 "New Olympic winter events: big air, slopestyle, ski cross, mixed team relays, mass start",
 "The Nordic countries and winter sport: Norway's medal record, Lahti, Falun, the birkebeiner races",
 "Winter fun and inventions: the snowmobile, the snow groomer, ski lifts, famous public ice rinks, igloos",
 "European club hockey: the Swedish, Finnish and Swiss leagues, the Spengler Cup, the Champions Hockey League",
]),
"extra-football": (t1.WEB, [
 "African and Asian football: Samuel Eto'o, Didier Drogba, Mohamed Salah, Son Heung-min, the 2002 World Cup, the Africa Cup of Nations",
 "Famous goals and free kicks: Roberto Carlos in 1997, Zidane's volley of 2002, Beckham against Greece, Van Basten in 1988",
 "Positions and tactics: the libero, the false nine, 4-4-2, pressing, the sweeper keeper",
 "Europe's other cups: the Europa League, the Conference League, the UEFA Super Cup, the Club World Cup",
 "Academies and wonderkids: La Masia, Ajax's school, Benfica, the Golden Boy award, the youngest debutants",
 "Balls, boots and kits: the Dassler brothers and Adidas and Puma, the Telstar ball, the Predator boot, shirt sponsors",
 "Chants and songs: You'll Never Walk Alone, Seven Nation Army, Three Lions, the Champions League anthem, ole ole",
 "Dutch, Portuguese and French clubs: Ajax, Feyenoord, Porto, Benfica, PSG, Marseille's 1993 title",
 "Brazilian legends: Garrincha, Zico, Romario, Ronaldo, Ronaldinho, Kaka, Neymar",
 "Legends of Argentina and Uruguay: Alfredo Di Stefano, Gabriel Batistuta, Luis Suarez, Diego Forlan, Angel Di Maria",
 "German and Italian legends: Franz Beckenbauer, Gerd Mueller, Lothar Matthaeus, Roberto Baggio, Paolo Maldini, Andrea Pirlo",
 "English and French legends: Bobby Charlton, Bobby Moore, Gary Lineker, Michel Platini, Thierry Henry, Zinedine Zidane",
 "Football firsts: the first red and yellow cards, the first televised match, goal-line technology, the first substitutes",
 "Euro 2024 in Germany and the European Championships of the 2020s: hosts, winners, records, the youngest scorers",
 "Small-sided football: futsal, beach soccer, table football, Olympic football and its age rule",
]),
"extra-myths": (t1.MYTH, [
 "Hera, Demeter, Hestia and Dionysus: what each rules, their symbols and festivals",
 "Lesser gods whose names live in words: Helios, Selene, Eos, Nike, Iris, Morpheus, Hypnos, Nemesis",
 "Asclepius and the symbols of medicine: the rod with a snake, Hygieia, the caduceus mix-up, the Hippocratic oath",
 "Pan, Chiron and the teachers of heroes: the pan flute, the wise centaur, panic",
 "Bellerophon, Cadmus, Atalanta and Pygmalion: heroes and stories outside the big cycles",
 "From Troy to Rome: Aeneas, Virgil's Aeneid, Romulus and Remus, the she-wolf",
 "Roman gods of their own and the calendar: Janus and January, Vesta, Saturnalia, months and weekdays named after gods",
 "Oracles, temples and festivals: the Pythia of Delphi, the games at Olympia for Zeus, the Parthenon, Dodona",
 "Wonders of the ancient world tied to the gods: the statue of Zeus, the temple of Artemis, the Colossus of Rhodes",
 "Greek myth in art: the Venus de Milo, Botticelli's Birth of Venus, the Laocoon group, the Winged Victory of Samothrace",
 "Greek myth in literature and theatre: Sophocles, Euripides, Ovid's Metamorphoses, Joyce's Ulysses, Shakespeare",
 "Greek myth in science: titanium, promethium, helium, the moons of Jupiter, the Achilles tendon, the atlas bone",
 "Places of the myths' world: Elysium, Tartarus, the river Lethe, the garden of the Hesperides, Plato's Atlantis",
 "Magic objects of the myths: the aegis, the helmet of invisibility, the winged sandals, the horn of plenty, ambrosia and nectar",
 "More from the Odyssey: Calypso, Nausicaa, Aeolus and the bag of winds, the herb moly, Mentor, how long the journey took",
 "Animals of the myths: Athena's owl, Zeus's eagle, the Calydonian boar, Arachne and the spider, Apollo's dolphins",
 "Zodiac signs and their Greek myths: Leo, Taurus, Gemini with Castor and Pollux, Aries and the golden ram, Sagittarius",
]),
"extra-pokemon": (t1.WEB, [
 "Pokemon of the Johto generation: Chikorita, Cyndaquil, Totodile, Togepi, Pichu, Celebi",
 "Pokemon of Hoenn and Sinnoh: Treecko, Torchic, Mudkip, Piplup, Lucario, Garchomp",
 "Popular Pokemon of later generations: Greninja, Zoroark, Mimikyu, Sylveon, Sprigatito, Fuecoco, Quaxly",
 "Comic characters of the series: Meowth, Psyduck, Slowpoke, Jigglypuff and its song, Wobbuffet",
 "Battle specials: Mega Evolution, Z-Moves, Dynamax and Gigantamax, Terastallizing, and the games that brought them",
 "Legendary trios and creators: the legendary birds and beasts, Kyogre and Groudon, Dialga and Palkia, Arceus",
 "Pokemon professors and their tree names: Oak, Elm, Birch, Rowan, Juniper, Sycamore",
 "Famous moves: Thunderbolt, Hyper Beam, Splash, Surf, Fly, Rest, Metronome",
 "Game rules by numbers: six Pokemon in a party, four moves, level 100, eight badges",
 "Ash's team through the years and the new heroes: Charizard, the Squirtle Squad, Greninja, Liko and Roy",
 "Pokemon music: the Gotta catch 'em all theme, the PokeRap, Lavender Town, the Pokemon Center jingle",
 "Pokemon in shops and apps: Happy Meal cards, Pokemon TCG Pocket, Pokemon HOME, the Poke Ball Plus",
 "Pokemon cities and their real models: Lumiose and Paris, Castelia and New York, Pokemon Legends: Z-A",
 "Eggs, baby Pokemon and trading: the Day Care, Ditto, trade evolutions such as Gengar and Alakazam",
 "Villain teams: Team Rocket, Aqua and Magma, Galactic, Plasma, Skull",
 "Rare cards and collectors: the Pikachu Illustrator card, first editions, grading, record sales",
 "Know them by colour and shape: which Pokemon is pink, blue, a turtle, a fox, a duck, a snake",
]),
}
for lang in ("uk", "en", "sk", "cs"):
    out, k = [], 0
    for cat, (rule, themes) in C.items():
        for i, t in enumerate(themes):
            out.append({"category": cat, "level": "spread", "theme": t, "mcq": k % 4 == 1, "n": 3, "rule": rule, "_o": i / len(themes)}); k += 1
    out.sort(key=lambda r: r.pop("_o"))
    Path(__file__).with_name(f"themes-tr2-{lang}.json").write_text(json.dumps({"themes": out}, ensure_ascii=False, indent=1))
    print(lang, len(out))
