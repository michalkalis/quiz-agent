"""Wave fun8-<lang> (sk, cs, en; core categories): only easy questions, new subtopics, 2026-12-28.
Why: the mixed game serves about half easy questions since 2026-12-25, but only a third of the fun core stock is easy.
Rule texts are the confirmed ones from fun6 (../fun-topup-2026-12-22/make_themes6.py). World-famous fictional worlds are allowed
in the core categories (docs/PRODUCT.md, founder 2026-12-25); only the ones about as famous as Harry Potter are used.
uk is left out: beta only, and 505 prepared uk questions already wait for the founder. Usage: make_themes8.py"""
import sys
from pathlib import Path
RUN = Path(__file__).parent
sys.path.insert(0, str(RUN / "../fun-topup-2026-12-22"))
import json, re
src = (RUN / "../fun-topup-2026-12-22/make_themes6.py").read_text().split("# (theme, easy?)")[0]
full = (RUN / "../fun-topup-2026-12-22/make_themes6.py").read_text()
exec(src.replace("RUN = Path(__file__).parent", "") + "def used" + full.split("def used")[1].split("for l in CELLS")[0].replace("(EASY if e", "(LEVEL if e"))
EXAMPLES = ("Examples of the right level: Which part of the body do rugby players stick out in the haka? (tongue) What does a footballer who puts the ball "
            "under his shirt after a goal announce? (a baby) Which vegetable does Shrek compare ogres to? (onion) ")
LEVEL = EASY + EXAMPLES
WORLD = "Ask what somebody who saw it once remembers: a thing, a place, a look, a habit. Never an ending, a death or a twist. "
T = {
 "sports": ["What is missing or wrong: one plain clue about a ball, racket, stick or board", "What players do before, during the break and after a match", "Things a referee holds, shows or blows",
  "Which body part does the work or gets hurt in which sport", "Children's games and sports from the playground and PE lessons", "Water and winter fun: pool, slide, sledge, skates, skis", "Bikes, helmets and the Tour de France for people who only see it on TV",
  "World-famous athletes: which sport do they do, how do we recognise them", "Olympic rings, flame, medals, podium and anthem", "Chess, darts, billiards, bowling and other sports for the pub", "Animals and sport: names of clubs, moves and yoga poses",
  "Sports shoes, shirts, caps and colours everybody recognises", "Football everybody knows, even people who hate football", "Tennis, golf and badminton in one plain clue", "Ice hockey and skating in one plain clue", "Gym and home exercise: what the exercise or machine looks like",
  "Fans in the stands: what they wave, shout, eat and drink", "Sporting expressions in everyday talk", "Sumo, karate, judo, fencing and boxing: what everybody has seen", "Climbing, hiking and camping"],
 "movies-music": ["Harry Potter: " + WORLD, "Star Wars: " + WORLD, "The classic Disney films (The Lion King, Frozen, Snow White, Cinderella, Aladdin): " + WORLD, "The Lord of the Rings and The Hobbit: " + WORLD, "James Bond and Indiana Jones: " + WORLD,
  "Pixar and DreamWorks (Toy Story, Finding Nemo, Shrek, Minions): " + WORLD, "Superheroes everybody knows (Batman, Superman, Spider-Man): " + WORLD, "Home Alone, Titanic, Jurassic Park and Back to the Future: " + WORLD, "ABBA, Queen, the Beatles, Michael Jackson: one plain clue",
  "What instrument, voice or thing makes that sound", "What is the famous song about, or which word is missing in its title", "Singers of today even parents know: looks, hits, nicknames", "Film monsters, villains and their famous weakness or habit", "What does the famous film hero always wear, eat, drive or say",
  "Films and songs of {home} everybody has seen or can sing", "Going to the cinema or a concert: what everybody does there", "Orchestra, choir, DJ and karaoke in one plain clue", "Dances in one plain clue", "Song and film titles with a colour, number, animal or day of the week", "Cartoon animals and what kind of animal they are"],
 "food-everyday": ["What do these three things have in common, or which one does not belong, in the kitchen", "What does it turn into when you cook, freeze, dry or bake it", "Fruit and vegetables that are not what they seem", "What the dish is called in {home} and what is inside", "Coffee, tea and hot drinks in one plain clue",
  "Pizza, burgers, sushi, tacos, kebab: what makes it what it is", "Spices, herbs and smells", "Things in the bathroom and the bedroom, one playful clue", "Things in a pencil case, wallet and drawer", "The car and the road: what the thing or light is for", "Laundry, ironing and cleaning tricks",
  "Money, shopping and receipts", "Numbers everybody knows from everyday life: dozen, clock, cards, dice", "Furniture and rooms, one playful clue", "Birthdays, weddings and New Year's Eve habits in {home}", "Sayings and proverbs of {home} with food or animals in them", "Eggs, milk, butter and cheese",
  "Tools and repairs: hammer, tape, screw, glue", "Sweets, ice cream and chewing gum", "Office and school things everybody uses"],
 "geography-world": ["Which country? One plain clue from its flag", "Which country? One clue from its shape or neighbour", "Which capital city? One famous sight or habit", "Which continent? Animals, deserts, people, records everybody knows", "Holiday countries by the sea: what you see, eat and hear there",
  "Mountains, deserts, jungles and ice: what everybody pictures", "Rivers, lakes, seas and waterfalls everybody knows", "{home}: towns, rivers, mountains and castles everybody knows from school trips", "{home} and its neighbours: borders, capitals, stereotypes (kind)", "The USA for everybody: cities, states, symbols",
  "Britain, France, Italy and Spain in one plain clue", "Japan, China, India and Thailand in one plain clue", "Australia, Africa and South America in one plain clue", "The Arctic and Antarctica: who and what lives there", "Transport that gives a city away: gondola, tram, yellow taxi, double-decker", "Which country does the souvenir or national dress come from"],
 "history": ["Napoleon, Caesar, Cleopatra and Columbus in one plain clue", "What was it used for? Old things from the attic", "Stone Age: fire, caves, mammoths, tools", "Pharaohs, pyramids and mummies in one plain clue", "Romans in one plain clue", "Knights, castles and princesses: true or false", "Pirates and Vikings: what everybody pictures",
  "The Moon landing, first flights and famous journeys", "Leonardo, Mozart, Einstein, Shakespeare and Van Gogh in one plain clue", "The Wild West: sheriffs, cowboys, saloons, gold", "School, letters and phones in grandma's time", "What did people use before it was invented", "Famous walls, towers, ships and statues and their story",
  "{home}: rulers, legends and famous people everybody knows, in one plain clue", "{home}: things, sweets, cars and shops from the 1970s to the 1990s (no politics)", "Clothes, hats, wigs and hairstyles of the past", "Which is older? Two things everybody knows", "The 1980s and 1990s everywhere: cassettes, walkmans, tamagotchi, first mobiles"],
 "science-nature": ["Which animal? One playful clue about how it looks", "Which animal? One playful clue about how it moves, sleeps or eats", "What does the animal use it for: trunk, hump, tail, stripes, pouch", "Which part of the body? One playful clue", "Senses, sleep, dreams, laughing and crying", "Skin, hair, nails and teeth", "Dogs and cats in one plain clue",
  "Birds everybody knows", "Spiders, snails, worms and other small creatures", "Sea animals in one plain clue", "Trees, leaves and seasons", "Flowers and mushrooms everybody knows", "The Sun, the Moon and the stars in one plain clue", "Planets in one plain clue", "Rain, snow, ice, wind and storms in one plain clue",
  "Hot and cold, light and heavy, floats and sinks", "Metals, stones and materials everybody has at home", "Computers, phones and the internet in one plain clue", "Which animal is faster, taller, heavier or louder", "Baby animals, eggs, nests and homes of animals"],
 "entertainment": ["Super Mario, Pac-Man, Tetris and Minecraft in one plain clue", "Sherlock Holmes, Dracula, Robinson Crusoe and Tarzan in one plain clue", "The Simpsons: " + WORLD, "Friends, The Big Bang Theory and Mr. Bean: " + WORLD, "Winnie-the-Pooh, the Moomins, the Smurfs and Asterix: " + WORLD, "Barbie, LEGO, Rubik's cube and other famous toys",
  "Fairy tales everybody knows, from an odd angle", "Bedtime stories and cartoons of {home}", "Chess, cards, Monopoly and other board games in one plain clue", "Instagram, TikTok, YouTube and emoji in one plain clue", "Magicians, clowns and circus in one plain clue", "TV shows of {home}: what everybody has seen in them",
  "World celebrities in one plain clue about looks or work", "Famous paintings, statues and museums in one plain clue", "Tom and Jerry, Scooby-Doo, Bugs Bunny and SpongeBob: " + WORLD, "Party games, charades and hide and seek", "Amusement park, zoo and fair", "Comics and heroes in costumes"]}
for l in ("sk", "cs", "en"):
    build("fun8", l, {k: len(v) for k, v in T.items()}, {k: [(t, 1) for t in v] for k, v in T.items()})
