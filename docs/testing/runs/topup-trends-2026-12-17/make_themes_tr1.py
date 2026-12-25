"""Wave tr1 (2026-12-17): trend themes from docs/research/question-theme-trends-2026-12-17.md, native per language.
Candidate NEW rotating categories (not in the server catalog yet; the founder decides whether they go live, so these
rows are NOT imported before that): extra-winter-sports, extra-football, extra-myths, extra-pokemon.
Trend batches inside core categories (imported like any top-up): classic novels on screen, awards history, the Moon
and space, K-pop, plus this year's local hits per language.
3 questions per theme. Writes themes-tr1-<lang>.json for uk, en, sk, cs. Usage: python3 make_themes_tr1.py"""
import json
from pathlib import Path

WEB = ("Any fact from 2025 or 2026 must come from a web page you opened and cite as the source; if you cannot check it, "
       "use a timeless fact about the subject instead. No predictions about events that have not happened yet.")
NOSPOIL = ("No spoilers: never mention an ending, a twist, a death or who wins in any film, series or book; for films "
           "and series of 2026 use only cast, makers, production and facts public before release.")
MYTH = ("Myths are stories: keep it light, ask about who is who, symbols, places, names and what they gave to language "
        "and culture; do not dwell on killings or cruelty. " + NOSPOIL)

COMMON = {
"extra-winter-sports": ("", [
 "Ice hockey basics: the rink, the lines, periods, penalties, icing and offside, the puck",
 "The Stanley Cup: its traditions, names on the cup, record winners, the Original Six",
 "Hockey legends: Wayne Gretzky, Mario Lemieux, Gordie Howe, Bobby Orr and their records",
 "NHL stars of today: Connor McDavid, Sidney Crosby, Leon Draisaitl, David Pastrnak, Nathan MacKinnon",
 "Olympic hockey history: the Miracle on Ice of 1980, Nagano 1998, the golden goal of Vancouver 2010",
 "The Ice Hockey World Championship: its history, famous finals, record champions, host cities",
 "Hockey goalies and their gear: the first mask and Jacques Plante, Dominik Hasek, Patrick Roy, the Zamboni",
 "Winter Olympics history: Chamonix 1924, host cities, the countries with the most medals",
 "Winter Olympics curiosities: the Jamaican bobsleigh team, Eddie the Eagle, Steven Bradbury's gold",
 "The Milano Cortina 2026 Winter Olympics: host towns and venues, the mascots Tina and Milo, the new sport of ski mountaineering",
 "Ski jumping: the Four Hills Tournament and its four hills, the V-style, ski flying, Adam Malysz, Ryoyu Kobayashi",
 "Biathlon: the rifle and the targets, the penalty loop, the race formats, Ole Einar Bjoerndalen, Martin Fourcade, Johannes Boe",
 "Alpine skiing: slalom to downhill, the crystal globe, Mikaela Shiffrin, Lindsey Vonn, Marcel Hirscher, Ingemar Stenmark",
 "Cross-country skiing and Nordic combined: classic and skating style, Marit Bjoergen, Johannes Klaebo, the Vasaloppet",
 "Figure skating: the jumps and how to tell them apart, Torvill and Dean, Yuzuru Hanyu, the scoring",
 "Speed skating and short track: the klap skate, the Dutch dominance, the oval, Martina Sablikova",
 "Bobsleigh, luge and skeleton: how they differ, the speeds, the famous tracks",
 "Curling: the stones and the brooms, the house, the hammer, where the granite comes from",
 "Snowboarding and freestyle skiing: the halfpipe, Shaun White, Chloe Kim, Ester Ledecka's two golds in two sports",
 "Famous ski races and slopes: the Streif in Kitzbuehel, the Lauberhorn in Wengen, night slalom in Schladming",
 "Snow and ice: how snowflakes form, avalanches, glaciers, why ice is slippery, artificial snow",
 "The history of skis, skates and sledges: the oldest skis, the first ski lift, the first artificial rink",
 "Winter sports on film: Cool Runnings, Miracle, Eddie the Eagle, The Mighty Ducks",
 "The World Junior hockey championship: its history, famous players who starred there, record champions",
 "Olympic winter traditions: the flame and torch relay, mascots through the years, medals and their design",
 "Unusual sports on ice and snow: bandy, ice climbing, skijoring, sled dog races such as the Iditarod",
 "Hockey nations and their teams: nicknames, emblems, famous jerseys, great rivalries",
 "The Winter Paralympics: the sports, sledge hockey, the sit-ski, how the Games began",
]),
"extra-football": (WEB, [
 "The first World Cups: Uruguay 1930, the Jules Rimet trophy, the Maracanazo of 1950, the Miracle of Bern",
 "World Cups from 1966 to 1990: England 1966, Pele's Brazil of 1970, Total Football, Maradona in 1986",
 "World Cups from 1994 to 2022: Zidane's France, Brazil's fifth star, Spain 2010, Germany's 7-1, Messi in Qatar",
 "The 2026 World Cup in the USA, Canada and Mexico: the hosts, the 48 teams, the stadiums, the final and the champion",
 "World Cup records: top scorers, most titles, the youngest and oldest players, the fastest goal",
 "World Cup mascots, balls and songs: from World Cup Willie to the Jabulani and Waka Waka",
 "Pele, Maradona and Cruyff: the facts every fan knows",
 "Lionel Messi and Cristiano Ronaldo: clubs, records, trophies, shirt numbers",
 "Stars of today: Erling Haaland, Kylian Mbappe, Jude Bellingham, Lamine Yamal and their clubs",
 "The Ballon d'Or: its history, record winners, famous winners who were not forwards",
 "The Champions League: the anthem, the trophy with big ears, Real Madrid's record, famous finals",
 "The European Championship: its history, surprise winners, Panenka's penalty, golden goals",
 "The Premier League: its start in 1992, the Invincibles, Leicester's title, the great managers",
 "Spanish football: El Clasico, La Masia, Real Madrid's galacticos, the tiki-taka years",
 "Italian and German football: catenaccio, the Milan derby, Bayern Munich, the yellow wall in Dortmund",
 "The rules and how they changed: offside, the back-pass rule, red and yellow cards, VAR, penalty shoot-outs",
 "The history of the game: the first rules of 1863, the oldest clubs, the first international match",
 "Great goalkeepers: Lev Yashin's Ballon d'Or, Gianluigi Buffon, Manuel Neuer, Iker Casillas, Petr Cech",
 "Great coaches: Alex Ferguson, Pep Guardiola, Jose Mourinho, Carlo Ancelotti, Jurgen Klopp",
 "Famous stadiums: Wembley, the Maracana, Camp Nou, the Santiago Bernabeu, San Siro, Old Trafford",
 "Club nicknames and crests: the Red Devils, the Old Lady, the Gunners, the Reds, Los Blancos",
 "National team nicknames and kits: the Selecao, Les Bleus, the Three Lions, the Albiceleste, the Oranje",
 "Record transfers and famous shirt numbers: Neymar's move, the number 10, the number 7 at Manchester United",
 "Famous derbies and rivalries: the Old Firm, Boca and River, the Manchester and Milan derbies, El Clasico",
 "South American football: the Copa America, the Copa Libertadores, Brazil and Argentina's great players",
 "Women's football: the World Cup, Marta, Megan Rapinoe, Alexia Putellas, record crowds",
 "Football curiosities: the hand of God, the fastest red cards, strange mascots, goalkeepers who scored",
 "Football in games and on screen: the FIFA video game series, Football Manager, Ted Lasso, Captain Tsubasa",
]),
"extra-myths": (MYTH, [
 "The twelve Olympians: who rules what on Mount Olympus",
 "Zeus: the thunderbolt, the eagle, his brothers and how he became king of the gods",
 "Poseidon and the sea: the trident, horses, the contest for Athens",
 "Athena: the owl, the olive tree, the Parthenon, how she was born",
 "Apollo and Artemis: the twins, the lyre and the bow, Delphi and its oracle",
 "Hermes, Hephaestus and Ares: the winged sandals, the forge, the god of war",
 "Aphrodite and Eros: the goddess from the sea foam, the golden apple, Cupid's arrows",
 "Hades and the underworld: Cerberus, the river Styx, Charon the ferryman, Persephone and the seasons",
 "The twelve labours of Heracles: the Nemean lion, the Hydra, the Augean stables, the golden apples",
 "How the Trojan War began: the apple of discord, the judgement of Paris, Helen of Sparta",
 "Heroes of the Trojan War: Achilles and his heel, Hector, Agamemnon, Ajax",
 "The Trojan horse: whose idea it was, Laocoon's warning, what the phrase means today",
 "The voyage of Odysseus: the Cyclops Polyphemus, the Sirens, Circe, Scylla and Charybdis, the lotus-eaters",
 "Ithaca and home: Penelope and her weaving, Telemachus, the bow of Odysseus, the dog Argos",
 "Homer and his epics: the Iliad and the Odyssey, how they were passed on, what an epic is",
 "Perseus: Medusa and her gaze, the winged horse Pegasus, Andromeda",
 "Theseus and the Minotaur: the labyrinth, Ariadne's thread, King Minos, the black sail",
 "Jason and the Argonauts: the Golden Fleece, the ship Argo, Colchis",
 "Daedalus and Icarus: the wax wings, the labyrinth's builder",
 "Prometheus and Pandora: the gift of fire, the box and what stayed inside",
 "Titans and the first gods: Cronus, Gaia, Uranus, Atlas holding the sky",
 "Monsters of Greek myth: the Hydra, the Chimera, the Sphinx, the Harpies, the Gorgons",
 "Creatures of Greek myth: centaurs, satyrs, nymphs, Pegasus, the phoenix",
 "The nine Muses and the arts: who they were, Mount Parnassus, words such as museum and music",
 "Orpheus and Eurydice, Narcissus and Echo, King Midas: famous short myths",
 "Sisyphus, Tantalus and Oedipus: famous punishments and the riddle of the Sphinx",
 "Greek gods and their Roman names: Jupiter, Neptune, Venus, Mars, Mercury, and the planets named after them",
 "Greek myth in everyday words: Achilles heel, Pandora's box, odyssey, panic, echo, atlas, mentor, titanic",
 "Greek myth in the night sky: Orion, Andromeda, Pegasus, Hercules, Cassiopeia, the Pleiades",
 "Greek myth in brands and logos: Nike, the Versace Medusa, Ajax, Hermes, Pandora, the Apollo programme",
 "Greek myth on screen and in games: Troy, Disney's Hercules, Percy Jackson, God of War, Clash of the Titans",
 "Christopher Nolan's film The Odyssey of 2026: the director, the cast, where it was shot, IMAX cameras, release facts",
 "Real places of the myths: Mount Olympus, Delphi, the site of Troy, Ithaca, Knossos, Mycenae",
 "Women of Greek myth: the Amazons, Atalanta, Ariadne, Cassandra, Penelope",
]),
"extra-pokemon": (WEB, [
 "Pikachu: the face of Pokemon, its type, its evolutions, its number in the Pokedex",
 "The first starter Pokemon: Bulbasaur, Charmander, Squirtle and what they evolve into",
 "Famous Pokemon of the first generation: Snorlax, Jigglypuff, Psyduck, Gengar, Magikarp and Gyarados",
 "Eevee and its evolutions: how many there are and what triggers them",
 "Legendary and mythical Pokemon: Mewtwo, Mew, Lugia, Ho-Oh, Rayquaza, the legendary birds",
 "Pokemon types: which type beats which, how many types there are, the types added later",
 "How Pokemon began: Satoshi Tajiri and his bug collecting, Game Freak, Red and Green in 1996, the Game Boy",
 "The Pokemon games through the generations: Gold and Silver, Ruby and Sapphire, Sword and Shield, Scarlet and Violet",
 "Pokemon regions and the real places behind them: Kanto, Johto, Hoenn, Kalos, Galar, Paldea",
 "The animated series: Ash Ketchum, Misty and Brock, Team Rocket, the theme song, Ash becoming champion",
 "Team Rocket and other rivals: Jessie, James, Meowth, Giovanni, Gary Oak",
 "Poke Balls and trainer gear: the Great, Ultra and Master Ball, the Pokedex, Potions, Rare Candy",
 "Gyms, badges and the Pokemon League: gym leaders of Kanto, the Elite Four",
 "Pokemon GO: the summer of 2016, Niantic, how catching works, gyms and raids, community days",
 "The Pokemon Trading Card Game: the first sets, the holographic Charizard, record prices, how a deck works",
 "Pokemon films: Mewtwo Strikes Back, Detective Pikachu and who voiced him",
 "Where the names come from: Pokemon as pocket monsters, puns in English names, names read backwards such as Ekans",
 "Real animals and objects behind Pokemon: Magikarp and the carp legend, Cubone, Vulpix, Sandshrew, Voltorb",
 "Odd and special Pokemon: Ditto, Magikarp, MissingNo, shiny Pokemon, Unown",
 "Pokemon by numbers: how many there were at first and how many now, the bestselling games, the franchise's worth",
 "Pokemon in the real world: the Pokemon jets, Pokemon Centers, the World Championships, mascots at big events",
 "Pokemon spin-offs: Pokemon Snap, Mystery Dungeon, Pokemon Sleep, Pokken, Pokemon Legends: Arceus",
 "Pokemon on Nintendo consoles: from the Game Boy and link cable to the Switch",
 "Ghost, Dragon and Fossil Pokemon: Gengar, Dragonite, Aerodactyl, Omanyte, Kabuto",
 "The 30th anniversary year of Pokemon in 2026: Pokemon Day, Pokemon Pokopia and the announced games",
]),
"entertainment": (NOSPOIL, [
 "Jane Austen: her novels, her heroines, the England of her time, the banknote with her portrait",
 "Pride and Prejudice on screen: the 1995 BBC series, the 2005 film, the 2026 Netflix series and its cast",
 "The Bronte sisters and their novels: Jane Eyre, Wuthering Heights, the pen names, Haworth",
 "Charles Dickens: Oliver Twist, A Christmas Carol, David Copperfield, his London",
 "Classic novels that became famous films and series: Little Women, Anna Karenina aside, Les Miserables, Dracula, Frankenstein",
 "K-pop and the Korean wave: BTS, BLACKPINK, KATSEYE, lightsticks, how idol groups are trained",
]),
"movies-music": (WEB + " " + NOSPOIL, [
 "The Oscars: how the statuette got its name, the big five awards, record winners, famous mix-ups",
 "Oscar firsts: the first ceremony, the first colour and the first foreign-language best picture, youngest and oldest winners",
 "The Golden Globes and other film awards: who gives them, the Cecil B. DeMille award, BAFTA, the Cesar",
 "The Grammy Awards: the gramophone trophy, record winners such as Beyonce, the big four categories",
 "The Super Bowl halftime show: its history, Michael Jackson's turn of 1993, the most watched shows",
 "Spotify and streaming records: the most streamed artists and songs, Wrapped, Bad Bunny's record years",
]),
"science-nature": (WEB, [
 "The Moon: its phases, the far side, tides, its distance, why we always see one face",
 "The Apollo programme beyond Apollo 11: Apollo 8, Apollo 13, the lunar rover, the last men on the Moon",
 "Artemis: NASA's return to the Moon, the Artemis II flight of 2026 and its four astronauts, the Orion capsule",
 "Solar and lunar eclipses: how they happen, totality, the corona, the total solar eclipse of August 2026 in Spain",
 "Rockets and launch sites: Saturn V, Falcon 9, Starship, Cape Canaveral, Kourou",
 "Life on the International Space Station: sleeping, eating, how long a day lasts, records for the longest stay",
]),
}
LOCAL = {
"uk": {
 "extra-winter-sports": ["Ukraine's Winter Olympic medals: Oksana Baiul in 1994, the biathlon relay of 2014, Oleksandr Abramenko's aerials gold",
                         "Ukrainian biathletes: the Semerenko sisters, Olena Pidhrushna, Dmytro Pidruchnyi",
                         "Ukrainians and hockey: Sokil Kyiv, Ruslan Fedotenko's Stanley Cups, NHL stars with Ukrainian roots such as Wayne Gretzky",
                         "Skiing in the Ukrainian Carpathians: Bukovel, Drahobrat, Slavske, the highest lifts"],
 "extra-football": ["Andrii Shevchenko: the Ballon d'Or of 2004, Milan, his goals for Ukraine",
                    "Valerii Lobanovskyi, Oleh Blokhin and the great Dynamo Kyiv teams: the Cup Winners' Cups, the 1975 Super Cup",
                    "Dynamo Kyiv and Shakhtar Donetsk in Europe: the 1999 semi-final, the 2009 UEFA Cup, the Brazilians of Shakhtar",
                    "Ukraine's national team: the 2006 World Cup quarter-final, Euro 2012 at home, Euro 2020, record scorers and caps"],
 "movies-music": ["Ukrainian screen and stage in 2026: the series Tykha Nava, The Voice of Ukraine, the year's most talked-about Ukrainian films and songs"],
 "sports": ["Oleksandr Usyk: undisputed champion in two weight classes, the Olympic gold of 2012, his 2026 fight at the Pyramids",
            "Elina Svitolina and Ukrainian tennis: her titles, Olympic bronze, the Australian Open, Marta Kostiuk, Dayana Yastremska"],
 },
"en": {
 "extra-winter-sports": ["American and Canadian Winter Olympic heroes: the 1980 hockey team, Sidney Crosby, Lindsey Vonn, Shaun White, Apolo Ohno",
                         "British winter sports stories: Torvill and Dean's Bolero, Eddie the Eagle, curling golds, skeleton champions",
                         "Outdoor hockey and its traditions: the Winter Classic, pond hockey, Hockey Night in Canada, playoff beards"],
 "extra-football": ["England's football story: 1966, Wembley, the Three Lions song, penalty heartbreaks, the Lionesses' European titles",
                    "Premier League legends: Alan Shearer's record, Thierry Henry, Wayne Rooney, Mohamed Salah, Erling Haaland",
                    "Soccer in the United States: the 1994 World Cup, MLS, David Beckham and Lionel Messi in America, the women's team's titles"],
 "sports": ["Darts: the board and its numbers, 180 and the nine-dart finish, Alexandra Palace, Phil Taylor, Luke Littler",
            "Tennis at the Australian Open: Melbourne Park, the surface, record champions, the heat rule"],
 },
"sk": {
 "extra-winter-sports": ["Slovak hockey legends: Peter Bondra, Miroslav Satan, Marian Hossa, Zdeno Chara, Pavol Demitra's number",
                         "Slovak hockey's big moments: gold in Gothenburg 2002, Olympic bronze of 2022, Juraj Slafkovsky as number one draft pick",
                         "Slovak winter Olympic medals: Anastasia Kuzmina's golds, Petra Vlhova's slalom gold, Radoslav Zidek's snowboard silver",
                         "Winter in the Tatras: Jasna and Chopok, Strbske Pleso and the 1970 world championship, the first cable cars"],
 "extra-football": ["Slovak football: Marek Hamsik's records, Milan Skriniar, the 2010 World Cup win over Italy, Euro 2016 and 2024",
                    "Slovak and Czechoslovak clubs and legends: Slovan Bratislava's 1969 Cup Winners' Cup, Spartak Trnava, the 1976 European champions from Slovakia",
                    "Czechoslovakia at World Cups and Euros: the finals of 1934 and 1962, Belgrade 1976 and Panenka's penalty"],
 "movies-music": ["Slovak film, TV and music in 2026: the film Svina and its record opening, Kavej 2, Let's Dance, Superstar, the year's Slovak hits"],
 "sports": ["Slovak sports stars everyone searched for in 2026: Juraj Slafkovsky, Petra Vlhova, Dominika Cibulkova, Simon Nemec"],
 },
"cs": {
 "extra-winter-sports": ["Czech hockey legends: Jaromir Jagr, Dominik Hasek, the Nagano 1998 team, David Pastrnak, the 2024 world title in Prague",
                         "Czech winter Olympic champions: Ester Ledecka, Martina Sablikova, Katerina Neumannova, Ales Valenta, Gabriela Koukalova's medals",
                         "Czech hockey traditions: the extraliga, famous clubs such as Sparta, Kometa and Pardubice, the golden hat-trick of 1999 to 2001",
                         "Winter in the Czech mountains: Spindleruv Mlyn, the Jizerska padesatka, Harrachov's ski flying hill, the Krkonose"],
 "extra-football": ["Czech football legends: Pavel Nedved's Ballon d'Or, Josef Masopust, Petr Cech, Tomas Rosicky, Karel Poborsky's lob",
                    "Czech football's big tournaments: Belgrade 1976 and Panenka's penalty, the Euro 1996 final, Euro 2004, the World Cup finals of 1934 and 1962",
                    "Czech clubs: Sparta and Slavia and their derby, Viktoria Plzen in the Champions League, Dukla Prague"],
 "movies-music": ["Czech film, TV and music in 2026: the film Pet svestek, Dream Team, StarDance, the Karlovy Vary festival, Ewa Farna"],
 "sports": ["Czech sports stars of today: Linda Noskova and Czech women's tennis, David Pastrnak, Ester Ledecka, Jakub Vadlejch"],
 },
}
for lang in ("uk", "en", "sk", "cs"):
    out, k = [], 0
    cats = list(COMMON)
    for cat in cats + [c for c in LOCAL[lang] if c not in COMMON]:
        rule, themes = COMMON.get(cat, (WEB, []))
        for t in LOCAL[lang].get(cat, []) + themes:
            out.append({"category": cat, "level": "spread", "theme": t.replace("Anna Karenina aside, ", ""), "mcq": k % 4 == 1, "n": 3, "rule": rule})
            k += 1
    # interleave the categories so every stream and every stop point covers all of them
    by = {}
    for r in out:
        by.setdefault(r["category"], []).append(r)
    order = sorted(out, key=lambda r: by[r["category"]].index(r) / len(by[r["category"]]))
    Path(__file__).with_name(f"themes-tr1-{lang}.json").write_text(json.dumps({"themes": order}, ensure_ascii=False, indent=1))
    print(lang, len(order), {c: len(v) for c, v in by.items()})
