"""The 18 band + topic cells of the approved catalog (app/family/topics.py) that had no questions in any language. scope = the child's way in."""
CELLS = [  # (band, category, English name, scope)
 ("kids_4_6", "family-animal-superpowers", "Animal superpowers", "Animals a preschooler knows and the amazing thing they can do: see in the dark, stick to walls, change colour, sleep standing, smell with the tongue, glow."),
 ("kids_4_6", "family-your-body", "Your body", "The child's own body: teeth, hair, nails, tongue, tummy, eyes, ears, skin, sleeping, sweating, hiccups, bones. Things they can look at or check right away, safely."),
 ("kids_7_9", "family-pokemon", "Pokémon", "Famous Pokémon a child knows from cards, the cartoon and games: looks, types, evolutions, Poké Balls, Ash and Pikachu, Team Rocket. Nothing that changes with new games."),
 ("kids_7_9", "family-football", "Football", "Football as a child plays and watches it: rules, positions, referee, cards, ball, goalkeeper, World Cup, famous players every child knows. No current records, clubs of a player or anything that changes."),
 ("kids_7_9", "family-animal-superpowers", "Animal superpowers", "Amazing senses, disguises, speed, strength, building and healing of animals a schoolchild has heard of. No killing or gory details."),
 ("kids_7_9", "family-dinosaurs", "Dinosaurs", "Dinosaurs for a schoolchild who loves them: famous kinds, how they lived, eggs, feathers, footprints, fossils, how scientists find things out, birds. No gory hunting, no dates."),
 ("kids_7_9", "family-gross-but-true", "Gross but true", "Gross but harmless and true: burps, snot, poo, earwax, sweat, spit, mould, smelly things and yucky animal habits, with a surprising why. Nothing unsafe to try."),
 ("kids_7_9", "family-records", "World records", "Biggest, smallest, fastest, tallest, loudest, longest in nature and the everyday world, where the child can guess the WINNER (an animal, a thing, a place), never the number or the year. Only records of nature or fixed facts that will not change soon."),
 ("kids_7_9", "family-how-things-are-made", "How things are made", "Where everyday things come from: chocolate, paper, glass, crayons, chewing gum, toothpaste, bread, ice cream, bricks, candles, T-shirts, coins, balls, rainbow sweets."),
 ("kids_10_12", "family-minecraft", "Minecraft", "Minecraft for a child who really plays: crafting, redstone basics, mobs and their quirks, biomes, enchanting, villagers, the Nether and the End as places, how the game was made. In every question say it is Minecraft. Stable facts only."),
 ("kids_10_12", "family-roblox", "Roblox", "Roblox as children know it: avatars, Robux, the studio, what players make, famous long-lived games by name (Adopt Me!, Brookhaven, Tower of Hell, Obby), blocky look, the name. No player counts, prices, no contact with strangers, no scandals. Stable facts from Wikipedia or official pages only."),
 ("kids_10_12", "family-football", "Football", "Football for a child who follows it: rules people argue about, positions, tricks, World Cup and European Championship, legends, stadiums, shirts, balls, nicknames. No current records, transfers or anything that changes."),
 ("kids_10_12", "family-could-it-work", "Could it work?", "What-if and could-it-work questions with a sure answer from real science: could you hear a shout on the Moon, would a helium balloon fly to space, can you cry in space, does an egg float in salty water, can a spider's thread hold a person. Mix yes/no with 'what would happen' and 'why not'. Safe and calm."),
 ("kids_10_12", "family-records", "World records", "Extremes of nature, buildings, animals, space and sport where the child can work out the WINNER (which animal, planet, country, thing), never the number or the year. Only facts that will not change soon."),
 ("kids_10_12", "family-space", "Space", "Planets, the Moon, the Sun, stars, astronauts' everyday life, rockets, rovers, space animals (kind stories only), black holes in plain words. No numbers of moons or anything that changes, no accidents."),
 ("kids_10_12", "family-food-science", "Food science", "Why food does what it does: popcorn, bread, cheese holes, onions, ice cream, chocolate, spicy peppers, fizzy drinks, eggs, jelly, honey, colours and smells. Nothing with heat, fire or knives to try alone."),
]
NATIVE = [  # written separately in every language: the content is the culture or the language itself
 ("kids_4_6", "family-fairy-tales", {"en": "Fairy tales", "sk": "Rozprávky a večerníčky", "cs": "Pohádky a večerníčky", "uk": "Казки та мультики"},
  "Fairy tales, bedtime cartoons and picture-book heroes every preschooler in {who} families knows: who has what, who lives where, what colour, what they say, who helps whom. Both the world's classics and the home ones. The child knows the story, so no fear of 'spoilers' of a classic fairy tale, but nothing scary: no killing, being eaten or dying."),
 ("kids_4_6", "family-sounds-and-funny-words", {"en": "Sounds and funny words", "sk": "Zvuky a smiešne slová", "cs": "Zvuky a legrační slova", "uk": "Звуки й кумедні слова"},
  "Animal and everyday sounds, how animals 'speak' in {lang} and in another language, rhymes, first letters, words that say what they do, funny real words, baby animals' names. Everything is asked by voice, so the sound must be easy to say and the answer clear. Language facts must be right in {lang}."),
]
UK_ONLY = [  # six older topics: English rows of kids-batch-en-2026-12-20 adapted into Ukrainian only (12-22: 69 approved, 6 to 17 per topic)
 ("kids_4_6", "family-dinosaurs", "Dinosaurs", ""), ("kids_4_6", "family-gross-but-true", "Gross but true", ""), ("kids_7_9", "family-lego", "LEGO", ""),
 ("kids_7_9", "family-minecraft", "Minecraft", ""), ("kids_10_12", "family-harry-potter", "Harry Potter", ""), ("kids_10_12", "family-spies-and-codes", "Spies and codes", "")]
N = 24          # facts per shared cell
N_NATIVE = 20   # rows per language for a native cell
NAMES = {"en": "English", "sk": "Slovak", "cs": "Czech", "uk": "Ukrainian"}
NAME_IN = {  # topic label stored on the row
 "family-animal-superpowers": {"sk": "Superschopnosti zvierat", "cs": "Superschopnosti zvířat", "en": "Animal superpowers", "uk": "Суперсили тварин"},
 "family-your-body": {"sk": "Tvoje telo", "cs": "Tvoje tělo", "en": "Your body", "uk": "Твоє тіло"},
 "family-pokemon": {"sk": "Pokémon", "cs": "Pokémon", "en": "Pokémon", "uk": "Покемони"},
 "family-football": {"sk": "Futbal", "cs": "Fotbal", "en": "Football", "uk": "Футбол"},
 "family-dinosaurs": {"sk": "Dinosaury", "cs": "Dinosauři", "en": "Dinosaurs", "uk": "Динозаври"},
 "family-gross-but-true": {"sk": "Fuj, ale pravda", "cs": "Fuj, ale pravda", "en": "Gross but true", "uk": "Фу, але правда"},
 "family-records": {"sk": "Rekordy", "cs": "Rekordy", "en": "World records", "uk": "Рекорди"},
 "family-how-things-are-made": {"sk": "Ako sa čo vyrába", "cs": "Jak se co vyrábí", "en": "How things are made", "uk": "Як це роблять"},
 "family-minecraft": {"sk": "Minecraft", "cs": "Minecraft", "en": "Minecraft", "uk": "Minecraft"},
 "family-roblox": {"sk": "Roblox", "cs": "Roblox", "en": "Roblox", "uk": "Roblox"},
 "family-could-it-work": {"sk": "Dalo by sa to?", "cs": "Šlo by to?", "en": "Could it work?", "uk": "Чи вийшло б?"},
 "family-space": {"sk": "Vesmír", "cs": "Vesmír", "en": "Space", "uk": "Космос"},
 "family-food-science": {"sk": "Jedlo ako veda", "cs": "Jídlo jako věda", "en": "Food science", "uk": "Їжа як наука"},
 "family-lego": {"uk": "LEGO"}, "family-harry-potter": {"uk": "Гаррі Поттер"}, "family-spies-and-codes": {"uk": "Шпигуни та шифри"},
 "family-fairy-tales": NATIVE[0][2], "family-sounds-and-funny-words": NATIVE[1][2]}
def cell_id(band, cat): return f"{band[5:].replace('_', '')}-{cat[7:]}"
