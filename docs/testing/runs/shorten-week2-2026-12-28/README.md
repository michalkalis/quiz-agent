# #261 — priame, jednoduché otázky: druhá týždenná dávka (2026-12-28/29)

**Zapísané v produkcii 2026-12-29 po súhlase foundera.** Prepis aj kontroly išli z predplatného, platia sa len vyhľadávacie vektory.

| | texty |
|---|---|
| vybrané najdlhšie živé otázky (25 až 40 slov, bez skúšaných v prvej dávke a bez anglických s uloženým prekladom) | 1 000 |
| skrátené a nezávisle overené | 970 |
| zapísané | 677 (en 263, sk 194, cs 191, uk 29) |
| zadržané, hrajú ďalej v starom znení | 292: fakty zlyhali 175, istota pod 0,90 74, jazyk 40, zdroj 3 |
| preskočené, text sa medzičasom zmenil | 1 |

Slová v strede 26 → 13, najdlhšia 22. Zadržané s nálezmi: `not-written.json`. Pri 35 je nález označený v otázke alebo odpovedi, väčšinou ide o drobnosť v novom znení (názov filmu, „vždycky“), preto sa nič nesťahovalo.

## Zvyšok prvej dávky

Všetkých 14 otázok (8 stiahnutých, 6 so sporným vysvetlením) má nové znenie, ktoré prešlo bránami, a je v hre (`leftovers.py`, `fix/leftover-fixes.json`). Päť sa pýta na inú vec, lebo pôvodný fakt bol sporný: `b4b12343`, `4e2d9a9c`, `6c0a1ff4`, `86006328`, `b1ad2318`. Opravená je aj `b57ef4d2`: česká otázka bola v hre po anglicky.

Kontrola v databáze (`run.sh verify`): 692 zapísaných textov, 0 chybných, 292 zadržaných nezmenených.

Beh sa po dvoch hodinách zastavil na časovom limite, 27 zvyšných otázok dobehlo druhým spustením.
