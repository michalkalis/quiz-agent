"""Wave uk2 (2026-12-17): genuinely easy Ukrainian questions (founder 2026-12-15: top up truly easy uk questions;
the blind rating of wave uk1 put only a quarter of the rows at easy). Same easy rule as ../uk-easy-2026-12-15.
Writes themes-uk2.json (2 questions per theme). Usage: python3 make_themes_uk2.py"""
import json
from pathlib import Path

EASY = ("EVERY QUESTION MUST BE GENUINELY EASY: at least 6 of 10 ordinary Ukrainian adults, not quiz fans, must be able to say "
        "the answer at once. Famous people, places, works and school-level facts asked directly: no exact years, no numbers "
        "beyond the everyday ones, no second-most or lesser-known names, no trick wording, no niche detail about a famous "
        "thing. Easy must still be pleasant: pick facts people are glad to know and do not give the answer away in the question.")
T = {
"food-everyday": ["Everyday Ukrainian dishes everyone knows: borshch, varenyky, holubtsi, salo, syrnyky, uzvar",
  "What common foods are made from: bread, cheese, butter, chocolate, raisins, popcorn, ketchup",
  "Famous dishes and the countries they come from: pizza, sushi, paella, croissant, hamburger, khachapuri",
  "Fruit and vegetables by colour, taste and how they grow", "Everyday drinks: tea, coffee, cocoa, milk, juice, kvass, lemonade",
  "In the kitchen: what tools and appliances are for", "Sweets and desserts everyone knows: ice cream, honey, Kyiv cake, napoleon, pancakes",
  "Everyday life basics: days, months, seasons, coins and banknotes, road signs and traffic lights",
  "Holiday tables and customs everyone knows: Easter paska and pysanky, Christmas kutia, birthday cake"],
"history": ["The best-known figures of Ukrainian history: Shevchenko, Khmelnytskyi, Yaroslav the Wise, Lesia Ukrainka, Franko",
  "Symbols of Ukraine everyone knows: the flag, the tryzub, the anthem, the hryvnia, Independence Day",
  "World history everyone learned at school: the pyramids, gladiators, knights, Columbus, the first flight to space",
  "Famous inventions and who made them: the light bulb, the telephone, the aeroplane, the printing press",
  "Famous rulers of the world: Cleopatra, Julius Caesar, Napoleon, Queen Elizabeth II",
  "The Cossacks as everyone knows them: the Sich, the hetman, the sharovary and the oseledets, Khortytsia",
  "Old Kyiv everyone knows: the founders Kyi, Shchek, Khoryv and Lybid, Saint Sophia, the Golden Gate, the Lavra"],
"geography-world": ["Ukraine on the map: the capital, the biggest cities, the main river, the seas, the highest mountain",
  "Famous capitals: Paris, London, Rome, Warsaw, Berlin, Tokyo, Washington",
  "World landmarks and their countries: the Eiffel Tower, the Colosseum, Big Ben, the Statue of Liberty, the pyramids",
  "Continents and oceans: how many, the biggest, the coldest, where which country lies",
  "Famous Ukrainian places everyone knows: Khreshchatyk, Lviv's Rynok square, the Odesa opera, Hoverla, Synevyr, Sofiivka",
  "Countries and what they are famous for: Japan, Egypt, Italy, Brazil, Australia, the Netherlands",
  "Ukraine's neighbours and their capitals", "Rivers, mountains and deserts everyone has heard of: the Nile, the Amazon, Everest, the Alps, the Sahara"],
"entertainment": ["Fairy tales everyone knows from childhood: Kolobok, Ripka, Rukavychka, Cinderella, Little Red Riding Hood, Pinocchio",
  "Books everyone knows: Harry Potter, The Little Prince, Winnie-the-Pooh, Sherlock Holmes, Kobzar",
  "Famous brands and what they make: Apple, Nike, Coca-Cola, IKEA, Toyota, LEGO, Samsung",
  "Games everyone has played: chess, checkers, dominoes, cards, Monopoly, hide and seek, tag",
  "The internet and phones in everyday life: Google, YouTube, Instagram, TikTok, emoji, Wi-Fi",
  "Famous cartoon and comic heroes: Mickey Mouse, Spider-Man, Batman, Shrek, the Minions, SpongeBob",
  "Popular TV shows and series everyone has heard of: Friends, Game of Thrones, Who Wants to Be a Millionaire, The Voice"],
"movies-music": ["Films everyone has seen: Home Alone, Titanic, The Lion King, Harry Potter, Avatar, Pirates of the Caribbean",
  "Ukrainian songs and singers everyone knows: Chervona Ruta, Okean Elzy, Ruslana, Verka Serduchka, Tina Karol",
  "World music stars everyone knows: Michael Jackson, The Beatles, Queen, Madonna, Shakira, Ed Sheeran",
  "Musical instruments everyone can name: piano, guitar, violin, drums, trumpet, bandura",
  "Cartoons for the whole family: Frozen, Masha... no Russian titles; Shrek, Madagascar, Cars, Kung Fu Panda, Mavka",
  "Famous actors and their best-known roles: Johnny Depp, Leonardo DiCaprio, Arnold Schwarzenegger, Jackie Chan, Jim Carrey",
  "Christmas and New Year songs and films everyone knows: Shchedryk, Jingle Bells, Last Christmas, Home Alone, the Grinch"],
"sports": ["Football everyone knows: how many players, the World Cup, Messi and Ronaldo, Shevchenko, Dynamo and Shakhtar",
  "Ukrainian sports stars everyone knows: the Klitschko brothers, Usyk, Bubka, Svitolina, Mahuchikh",
  "The Olympic Games everyone knows: the rings, the medals, the flame, summer and winter",
  "Basic rules of popular sports: basketball, volleyball, tennis, hockey, boxing",
  "Sports gear: which ball, racket, stick or glove belongs to which sport",
  "World sports legends everyone knows: Usain Bolt, Michael Jordan, Muhammad Ali, Michael Schumacher, Serena Williams",
  "Winter sports everyone knows: skiing, skating, hockey, biathlon, sledging, snowboarding"],
"science-nature": ["Animals everyone knows: the biggest, the fastest, the tallest, what they eat, where they live",
  "The human body basics: the heart, the lungs, bones, teeth, the five senses",
  "Space basics: the Sun, the Moon, the planets, stars, the first person in space, the first on the Moon",
  "Nature in Ukraine: the stork, the nightingale, kalyna, the sunflower, the oak, the wolf and the fox",
  "School science everyone remembers: water freezes and boils, gravity, the rainbow, magnets, the seasons",
  "Pets and farm animals: cats, dogs, cows, horses, hens and what they give us",
  "Plants and trees everyone knows: wheat, the apple tree, the birch... prefer the oak, the willow, the rose, the cactus, mushrooms",
  "Weather and the sky: rain, snow, thunder and lightning, wind, clouds, day and night"],
}
out = []
for cat, themes in T.items():
    for i, t in enumerate(themes):
        t = t.replace("Frozen, Masha... no Russian titles; ", "Frozen, ").replace("the birch... prefer ", "")
        out.append({"category": cat, "level": "easy", "theme": t, "mcq": i % 4 == 2, "n": 3, "rule": EASY, "_o": i / len(themes)})
out.sort(key=lambda r: r.pop("_o"))
Path(__file__).with_name("themes-uk2.json").write_text(json.dumps({"themes": out}, ensure_ascii=False, indent=1))
print(len(out))
