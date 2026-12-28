# #261 — priame, jednoduché otázky: prvá týždenná dávka (2026-12-26)

**Zapísané v produkcii 2026-12-28 po súhlase foundera.** Prepis, kontroly aj skúška išli z predplatného, platené kľúče boli vypnuté.

## Skrátenie

Živých otázok nad pravidlom je 2 610 (počítané v produkcii, len čítanie). Dávka je 600 najdlhších (28 až 48 slov). Vynechané: 372 otázok zadržaných od decembra a 70 anglických s uloženým prekladom, ktorý by po zmene zastaral.

| | texty |
|---|---|
| skrátené a nezávisle overené | 580 |
| neprešlo kontrolou ani na druhý pokus (ostáva dlhý text) | 20 |

Slová v strede 29 → 14, najdlhšia 22. Krátky kontext + otázka: 106 z 580. Dvojice pred a po: `pairs.md`.

## Opravy textu

Opravy sú písané ručne (`fix/texts.py`), kontrola významu je iné zadanie (`meaning.py`, zachytila 8 z 8 podstrčených chýb). Skutočné brány gates-v2 (jazyk, fakty celej otázky proti zdroju) bežali na lokálnej kópii riadkov (`rehearse.py`).

| skupina | spolu | prešlo | zadržal jazyk | zadržali fakty |
|---|---|---|---|---|
| #238 — brány kvality otázok: sk/cs jazyk | 89 | 63 | 8 | 18 |
| zadržané detské otázky (sk 54, cs 36) | 90 | 82 | 3 | 5 |
| #259 — krátke možnosti: nad 40 znakov | 19 | 15 | 2 | 2 |

Prešlo 160 (`fix/fixes-passed.json`), neprešlo 38 (`fix/held.json`, treba druhé kolo). Pri zápise bežia brány znova, výsledok sa môže o pár otázok líšiť.

## Výsledok zápisu (2026-12-28)

| | pripravené | zapísané | zadržané |
|---|---|---|---|
| skrátené otázky | 580 | 394 (en 184, cs 102, sk 100, uk 8) | 186: fakty 149, jazyk 35, iné 2 |
| #238 — brány kvality otázok: sk/cs jazyk | 89 | 79 | 10 |
| detské otázky | 90 | 86 | 4 |
| #259 — krátke možnosti | 19 | 16 | 3 |

Spolu 575 zapísaných, z toho 165 vrátených do hry. Kontrola v databáze (`run.sh verify`): každý zapísaný text je schválený presne v tomto znení a má nový vyhľadávací vektor, žiadna zadržaná otázka sa nezmenila. Opravy zahŕňajú druhé kolo (`fix/round2.json`).

**Zadržané skrátené otázky hrajú ďalej v starom znení.** Pri 106 našla dnešná kontrola faktov nález: 86 len vo vysvetlení, 20 v otázke alebo odpovedi. Zoznam s nálezmi: `not-written.json`.

## Otázky s vecným nálezom (2026-12-28, súhlas foundera)

| skupina | spolu | opravené a skrátené v hre | ostáva |
|---|---|---|---|
| nález len vo vysvetlení | 86 | 80 | 6 hrá v starom znení |
| nález v otázke alebo odpovedi | 20 | 12 | 8 je stiahnutých z hry |

- Všetkých 20 bolo najprv stiahnutých (`pull.py`, nález je uložený pri otázke, späť sa vracia zmenou stavu na schválené).
- Sporné tvrdenie sa z vysvetlenia odstránilo (`explain_fix.py`), pri 19 otázkach až ručne v druhom kole (`disputed_round2.py`). Texty: `fix/disputed.json`, `fix/disputed2.json`. Každý zapísaný text prešiel celými bránami.
- Ostáva v starom znení: `26591f55`, `b1ad2318`, `6763d96d`, `382d42f0`, `d7912572`, `e81fd1e9`.
- Mimo hry: `825504cd`, `585289e2`, `86006328`, `e4e914c0` (oprava neprešla), `b4b12343`, `4e2d9a9c`, `35ae6287`, `6c0a1ff4` (sporný samotný fakt, oprava sa neskúšala).
- Nezhoda kontroly: fakt o vode namiesto piva v klube Haçienda v češtine prešiel (`42428c0a`, v hre), v angličtine nie (`35ae6287`, mimo hry). Treba posúdiť spolu.

Kontrola v databáze po všetkých zápisoch: 667 zapísaných textov, 0 chybných, 107 zadržaných nezmenených.

## Postup zápisu

- skrátené: `shorten_questions.py apply --factcheck subscription --paid-sample 0 --execute`, po 100;
- opravy: `apply_reviewed_fixes.py --fixes-file fix/fixes-passed.json --factcheck subscription --paid-sample 0 --execute`.

Zapíše sa len text, ktorý prejde; neprešlá živá otázka hrá ďalej so starým textom. Pôvodný text ostáva v zázname otázky.
