# #261 — priame, jednoduché otázky: prvá týždenná dávka (2026-12-26)

Do produkcie sa zatiaľ nič nezapísalo. Prepis, kontroly aj skúška išli z predplatného, platené kľúče boli vypnuté.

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

## Zápis (po súhlase)

- skrátené: `shorten_questions.py apply --factcheck subscription --paid-sample 0 --execute`, po 100;
- opravy: `apply_reviewed_fixes.py --fixes-file fix/fixes-passed.json --factcheck subscription --paid-sample 0 --execute`.

Zapíše sa len text, ktorý prejde; neprešlá živá otázka hrá ďalej so starým textom. Pôvodný text ostáva v zázname otázky.
