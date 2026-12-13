# #261 — Priame, jednoduché otázky

**Triage:** enhancement · in-progress
**Zdroj:** founder 2026-12-13 (pripomienky testerov): otázky sú písané komplikovane, pred otázkou býva príbeh alebo zaujímavosť. „Čím jednoduchšia otázka, tým lepšie.“ Nové ukrajinské otázky už v tomto štýle.

## Stav (merané 2026-12-13 na vzorkách z repozitára, nie na celej produkcii)

- Otázka má v strede 23 až 25 slov, desatina nad 31 až 37. Dve a viac viet: en 49 %, sk 80 %, uk 99 %.
- Dĺžku otázky pre dospelých nič neobmedzuje. Zadania pre generovanie tlačia opačne: „skryté odhalenie“, prekvapenie, oporné body v texte otázky, voľnosť tvaru. Pravidlo krátkej otázky je len mäkké a v týždennom behu vypnuté.
- Nástroj na hromadné skrátenie otázok neexistuje. Bezpečný zápis zmeneného textu existuje (#238 — kontrolné brány otázok): zmena textu vráti otázku na kontrolu a preklady označí ako zastarané.
- Príklad: „Štvrtá séria seriálu Stranger Things v roku 2022 vrátila na vrchol svetových rebríčkov pieseň Running Up That Hill z roku 1985. Ktorá britská speváčka ju pôvodne naspievala?“ → „Ktorá speváčka naspievala pieseň Running Up That Hill?“

## Cieľ

Otázka je jedna priama veta, ktorú hráč pochopí na jedno počutie. Zaujímavosť je vo vysvetlení po odpovedi.

## Otvorené u foundera (rozhodovacia stránka 2026-12-13)

1. Štýl: jedna veta do asi 15 slov / krátky kontext a otázka do 20 slov / mix.
2. Existujúce otázky: prepísať všetky od najdlhších / len nad 30 slov / len nové.
3. Počet nových ukrajinských otázok: 100 / 300 / 500.

Mení to doterajšiu kalibráciu kvality (odmena za prekvapenie, trest za klišé): prekvapenie ostáva vo výbere faktu a vo vysvetlení, nie v znení otázky. Rubriku hodnotenia upraviť až po rozhodnutí 1.

## Kroky

1. **Režim priamej otázky za prepínačom, predvolene vypnutý** (PR `feat/261-plain-question-stems`): jedno pravidlo pre všetky cesty generovania, pevný strop dĺžky a jednej vety, test, že vypnutý prepínač nič nemení.
2. **Ukážka: 30 ukrajinských otázok** z predplatného, bez importu (`docs/testing/runs/uk-plain-pilot-2026-12-13/`). Founder posúdi na ukážkach.
3. Po rozhodnutí 1: doladiť pravidlo a hodnotiacu rubriku, zapnúť pre všetky jazyky a týždenný beh.
4. Po rozhodnutí 3: dávka ukrajinských otázok z predplatného, slabé kategórie prvé (geografia 19, jedlo 22, zábava 23), import cez kontrolné brány.
5. Po rozhodnutí 2: nástroj na prepis existujúcich otázok (nové zadanie „skráť, fakt nemeň“, zápis cez bezpečnú cestu, kontrola faktov z predplatného s platenou vzorkou), po dávkach od najdlhších, aby schválených otázok v App Store verzii nikdy výrazne neubudlo; preklady sk/cs prepísať spolu s anglickým originálom.
6. Merať: dĺžka otázok pred a po, podiel zamietnutých kontrolou, hodnotenia otázok od hráčov.

## Riziká

- Priama otázka môže byť nejednoznačná alebo príliš ľahká; pravidlo žiada najmenší nutný spresňujúci údaj.
- Prepis mení text schválených otázok: každá musí znova prejsť kontrolou faktov.
