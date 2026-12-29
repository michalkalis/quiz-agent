"""Hand-written fixes for the pulled questions -> fix/pulled-fixes.json for apply.sh fixes. Left pulled on purpose: Dřevorubec (shot in several places), Kofo (town disputed), Pikachu (wrong reason), Prim (which flower is disputed), Dedo Mráz (date disputed)."""
import json
from pathlib import Path
run = Path(__file__).parent
Q, X, A, L, O = "question", "explanation", "correct_answer", "alternative_answers", "possible_answers"
D = {
"2244e673": {Q: "Co znamená latinské slovo nebula?", A: "mlha", L: ["mlhovina", "pára", "oblak", "opar"], X: "Astronomové stejným slovem označují mlhoviny, oblaka plynu a prachu ve vesmíru."},
"56ed2f09": {Q: "Jak se jmenuje Popelčin kůň ve filmu Tři oříšky pro Popelku?", A: "Jurášek", O: {"a": "Bělouš", "b": "Jurášek", "c": "Šemík"}, X: "Při natáčení ho nehrál jeden kůň, ale hned tři."},
"97beef6c": {Q: "O kterou část klasického kostýmu přišel Superman ve filmu Muž z oceli z roku 2013?", O: {"a": "o plášť", "b": "o červené trenky", "c": "o znak na hrudi"}, X: "Superman do té doby nosil červené trenky přes modrý přiléhavý oblek."},
"b2e9f5f6": {X: "Eno se podílel na skladbě Prophecy Theme."},
"c5493980": {Q: "Zhruba kolik let před románem Duna se odehrává trilogie Legends of Dune?", X: "Trilogii napsali Brian Herbert a Kevin J. Anderson. Popisuje dávnou válku lidí s myslícími stroji."},
"ccc323b7": {Q: "Z jaké dětské stavebnice sestavil Otto Wichterle o Vánocích 1961 přístroj na výrobu měkkých kontaktních čoček?", X: "Přístroj sestavil doma a odléval na něm čočky."},
"d3d6c071": {Q: "Ze kterých dvou slov vzniklo slovo teknival?", A: "tekno a festival", L: ["techno a festival", "festival a tekno", "festival a techno"], X: "Tekno je styl elektronické taneční hudby."},
"d4116728": {Q: "Kterou domácí práci podle tradice zakazovaly ženám na svatou Lucii?", A: "Předení", O: {"a": "Předení", "b": "Vaření polévky", "c": "Krmení slepic"}, X: "Zákaz kontrolovaly takzvané lucky, ženy zahalené v bílém."},
"d7d4b1aa": {Q: "Kterou firmu založili Steve Jobs a Steve Wozniak po práci na hře Breakout?", X: "Wozniak navrhl zapojení hry Breakout. Apple vznikl v roce 1976."},
"f85d20c3": {Q: "Ke které národnostní menšině v Česku patří zpěvačka Ewa Farna?", A: "k polské", L: ["polská", "Poláci", "k Polákům", "polské"], X: "Ewa Farna vydává alba česky i polsky."},
"fe1efa30": {Q: "Který režisér natočil horor Panna a netvor i slovenskou pohádku Galoše šťastia?", X: "Panna a netvor je jeho temná verze Krásky a zvířete."},
"8f90c8c7": {Q: "What new name did DC give its original Captain Marvel in 2011?", X: "Shazam is also the magic word that turns Billy Batson into the hero."},
"8bd2aa09": {Q: "What shape are the watermelons Japanese farmers grow in containers to make them easier to stack?", O: {"a": "Cube", "b": "Star", "c": "Ring", "d": "Cone"}, X: "They cost much more than round ones, so people mostly buy them as a novelty."},
"cbfde982": {Q: "What is the oblong shape of old English mince pies traditionally said to represent?", X: "According to tradition, the pie stood for the crib of the baby Jesus."},
"f0f21f14": {Q: "What colour was the Statue of Liberty when it was new?", A: "Copper brown", L: ["Copper", "Copper-coloured", "Brown", "Reddish-brown", "Dull brown", "Bronze-coloured"], X: "The statue's skin is made of copper, which turned green as it weathered."},
"117deb93": {Q: "Ktorý herec hral Spider-Mana vo filme z roku 2002, v ktorom mu pavučina vychádza priamo zo zápästí?", X: "V komiksoch si Peter Parker prístroje na pavučinu vyrobil sám."},
"09e0cec8": {Q: "Po ktorom vtákovi je pomenovaná vila v Atlante, ktorá v druhom filme Hunger Games hrala sídlo prezidenta Snowa?", X: "Vila sa volá Swan House, teda Labutí dom. Patrí k historickému centru v Atlante."},
"3d9751e8": {Q: "Z ktorého módneho domu pochádzajú motýlie šaty, ktoré nosí Effie v druhom filme Hunger Games?", X: "Šaty pochádzajú zo skutočnej kolekcie, ktorú značka ukázala na prehliadke."},
"761118ec": {Q: "Koľké Hladové hry opisuje kniha Suzanne Collins o mladom Coriolanusovi Snowovi?", X: "Kniha sa odohráva 64 rokov pred prvým dielom série."},
"aaa4cb43": {Q: "Ktorý hmyz pripomínajú ornitoptéry vo filme Duna z roku 2021?", X: "Ornitoptéra je lietajúci stroj, ktorý máva krídlami."},
"bdf94088": {Q: "Ktorý motýľ sa pri kvetoch vznáša na mieste ako kolibrík?", A: "lišaj marinkový", L: ["lišaj", "lyšaj", "lyšaj marinkový", "marinkový lišaj"], X: "Nektár saje dlhým cuciakom a na kvet si pritom nesadá."},
"dacedc00": {Q: "Pravda, alebo nepravda? K druhému filmu Hunger Games vyšla kolekcia líčenia inšpirovaná dištriktmi Panemu.", X: "Kolekciu vydala v roku 2013 značka CoverGirl."},
"ffbe00dd": {Q: "V ktorej krajine stojí alpská pevnosť Bard, kde sa nakrúcal film Avengers: Age of Ultron?", X: "Pevnosť je v údolí Aosta a vo filme predstavovala vymyslenú krajinu Sokovia."},
"6714ad0f": {Q: "На честь кого зі своїх рідних Метт Ґрейнінґ назвав Гомера Сімпсона?", X: "Батька Метта Ґрейнінґа звали Гомер."},
"841d775e": {Q: "Без яких металевих деталей козацький майстер збудував дерев'яний Троїцький собор у Самарі?", X: "Собор збудували у XVIII столітті без жодного залізного цвяха."},
"d6eaa9cd": {Q: "Що означає слово «ріг» у назві міста Кривий Ріг?", A: "Мис", L: ["Мис між річками", "Кут землі", "Клин землі", "Місце злиття річок"], X: "Так називали довгий кривий мис біля злиття річок Саксагань та Інгулець."},
"e5c6d58f": {Q: "Молоко якої тварини є основою традиційної гуцульської бринзи?", X: "Її роблять у Карпатах, і овечого молока в ній має бути щонайменше 80 відсотків."},
"81fd9220": {Q: "Which nut hangs beneath a pear-shaped fruit and has a shell that can irritate the skin?", X: "Cashews belong to the same plant family as poison ivy and mango."},
}
live = {}
for f in ("batch.json", "parents.json", "shard-x0.json"):
    for i in json.load(open(run / f))["items"]: live[i["id"][:8]] = i
out = [{"id": live[k]["id"], "field": n, "old": live[k][n], "new": v} for k, d in D.items() for n, v in d.items() if live[k][n] != v]
json.dump({"fixes": out}, open(run / "fix/pulled-fixes.json", "w"), ensure_ascii=False, indent=1)
print(len(D), len(out), [k for k in D if live[k]["headline_answer"]])
