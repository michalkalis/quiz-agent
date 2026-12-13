# #261 — Priame, jednoduché otázky

**Triage:** enhancement · in-progress
**Zdroj:** founder 2026-12-13 (pripomienky testerov): otázky sú písané komplikovane, pred otázkou býva príbeh alebo zaujímavosť. „Čím jednoduchšia otázka, tým lepšie.“ Nové ukrajinské otázky už v tomto štýle.

## Stav (merané 2026-12-13 na vzorkách z repozitára, nie na celej produkcii)

- Otázka má v strede 23 až 25 slov, desatina nad 31 až 37. Dve a viac viet: en 49 %, sk 80 %, uk 99 %.
- Dĺžku otázky pre dospelých nič neobmedzuje. Zadania pre generovanie tlačia opačne: „skryté odhalenie“, prekvapenie, oporné body v texte otázky, voľnosť tvaru. Pravidlo krátkej otázky je len mäkké a v týždennom behu vypnuté.
- Nástroj na hromadné skrátenie otázok neexistuje. Bezpečný zápis zmeneného textu existuje (#238 — kontrolné brány otázok): zmena textu vráti otázku na kontrolu a preklady označí ako zastarané.
- Príklad: „Štvrtá séria seriálu Stranger Things v roku 2022 vrátila na vrchol svetových rebríčkov pieseň Running Up That Hill z roku 1985. Ktorá britská speváčka ju pôvodne naspievala?“ → „Ktorá speváčka naspievala pieseň Running Up That Hill?“

## Cieľ

Otázka je väčšinou jedna priama veta, ktorú hráč pochopí na jedno počutie. Zaujímavosť je vo vysvetlení po odpovedi.

## Rozhodnutia foundera (2026-12-13)

1. **Štýl: „väčšinou priamo, občas s príbehom“.** Asi štyri z piatich otázok sú jedna priama veta (cieľ do 15 slov, strop 18). Asi jedna z piatich smie mať pre pestrosť krátky kontext a otázku: najviac dve krátke vety, spolu do 22 slov, kontext len ak bez neho otázka nie je zaujímavá alebo jednoznačná; nikdy druhá zaujímavosť ani zoznam rokov.
2. **Platí pre všetky NOVÉ otázky vo všetkých jazykoch** odteraz, týždenný beh aj predplatné.
3. **Existujúce otázky prepísať všetky, od najdlhších.** Dlhé otázky vypadnú z App Store verzie, kým nie sú skrátené a znova skontrolované.
4. **500 nových ukrajinských otázok** podľa nového pravidla.

Prekvapenie ostáva vo výbere faktu a vo vysvetlení, nie v znení otázky: hodnotiaca rubrika už netrestá priamu otázku, trestá príbeh pred otázkou (krok 3).

## Kroky

1. ✅ **Režim priamej otázky za prepínačom** (PR #1214, `GEN_PLAIN_STEM`): jedno pravidlo pre všetky dospelé cesty generovania, pevný strop dĺžky, test, že vypnutý prepínač nič nemení.
2. ✅ **Ukážka: 28 ukrajinských otázok** z predplatného, bez importu (`docs/testing/runs/uk-plain-pilot-2026-12-13/`): medián 9 slov, žiadna otázka s dvoma vetami.
3. ✅ **Pravidlo podľa rozhodnutia 1, predvolene zapnuté** (PR `feat/261-plain-questions-default`):
   - zadanie: mix štyri z piatich priamo, jedna z piatich s krátkym kontextom (verzia pravidla `2026-12-13b`);
   - strážca: jedna veta do 18 slov alebo dve vety spolu do 22 slov, inak zahodiť; kontextové otázky najviac 30 % dávky (aspoň jedna), nadbytočné zahodí ScoringStage a doplnenie ich vygeneruje znova;
   - zapnuté pre všetky dospelé cesty a jazyky, týždenný beh ho má pripnuté (`fresh_pins`); `GEN_PLAIN_STEM=0` je vypínač;
   - detské zadanie a otvorená hádanková časť (asi 4 % dospelej objednávky, hádanka potrebuje úvod) ostávajú bez pravidla;
   - rubrika (`question_critique_v2.md`, `multi_model_scorer`): prekvapenie sa hodnotí podľa faktu a vysvetlenia, priama otázka nie je chyba, príbeh pred otázkou je výplň.
4. [~] Dávka 500 ukrajinských otázok z predplatného, slabé kategórie prvé (geografia 19, jedlo 22, zábava 23), import cez kontrolné brány. **Pripravené na suchý beh, zatiaľ neimportované** (`docs/testing/runs/uk-plain-500-2026-12-13/`): ostalo 505 z 590 vyrobených, 30 % s výberom možností, medián 9 slov. Šesť redaktorov otvorilo zdroj pri 372 otázkach a našlo 55 vecných chýb, väčšinou vo vysvetlení. Otázok s krátkym kontextom je len 1 %, model ten tvar sám skoro nevolí. Import (`run_import.sh --execute`) spustí agent až na pokyn foundera.
5. Nástroj na prepis všetkých existujúcich otázok (nové zadanie „skráť, fakt nemeň“, zápis cez bezpečnú cestu, kontrola faktov z predplatného s platenou vzorkou), po dávkach od najdlhších; dlhé otázky dovtedy vypadnú z App Store verzie (rozhodnutie 3), sledovať, aby schválených otázok neubudlo príliš; preklady sk/cs prepísať spolu s anglickým originálom.
6. Merať: dĺžka otázok pred a po, podiel zamietnutých kontrolou, hodnotenia otázok od hráčov.

## Riziká

- Priama otázka môže byť nejednoznačná alebo príliš ľahká; pravidlo žiada najmenší nutný spresňujúci údaj.
- Prepis mení text schválených otázok: každá musí znova prejsť kontrolou faktov.
