# #261 — skrátenie existujúcich otázok: pilot 2026-12-13 (bez zápisu)

Nástroj `apps/quiz-pack-api/scripts/shorten_questions.py`. Plán z produkcie len čítaním (`SET TRANSACTION READ ONLY` cez SSH tunel), prepis a nezávislá kontrola z predplatného (`session:opus`, platené kľúče v behu zablokované). Do databázy sa nič nezapísalo, `apply` sa nespúšťal.

Výber: 40 najdlhších zadržaných anglických, 20 slovenských a 10 českých otázok (`run.sh plan`, potom `rewrite`, `rewrite --retry-failed`, `report`). Texty živého fondu sú tu podľa precedensu `sk-question-rewrite-2026-09-25/rewrite-sk.json`.

| výsledok | en | sk | cs | spolu |
|---|---|---|---|---|
| skrátené a overené | 35 | 19 | 10 | 64 |
| `cannot_shorten` | 2 | 0 | 0 | 2 |
| neprešlo deterministickou kontrolou | 2 | 1 | 0 | 3 |
| neprešlo nezávislou kontrolou | 1 | 0 | 0 | 1 |

- Slová v overených otázkach: medián 42 → 13 (en 42 → 14, sk 41 → 12, cs 42 → 13,5), najdlhšia po skrátení 22. Krátky kontext + otázka: 10 zo 64. Vysvetlenie zmenené (presunutá zaujímavosť) v 49 zo 64.
- Prvé kolo: 57 overených, 8 neprešlo kontrolou (hlavne nejednoznačnosť po vypustení jedinej stopy), 5 deterministickou kontrolou (2× možnosti čítané v otázke, 2× skloňované „Duny“ ako falošný poplach, opravené, v jednej z nich aj naozaj pridané meno „Frank“; 1× odpoveď v otázke). Druhý pokus s dôvodom zamietnutia opravil 7 z 13.
- `cannot_shorten`: obe otázky čítajú možnosti v texte otázky (`text_multichoice`), s možnosťami sa do pravidla nezmestia. Takých je v celom pláne 18.
- Spotreba: 22 volaní, 148k vstupných a 61k výstupných tokenov; týždenný limit 22 % → 23 % (vrátane práce samotnej session).

Celý plán (len čítanie, 2026-12-13): otázky en 1 480, sk 991, cs 965, uk 180 (z toho zadržané 538 / 283 / 240 / 29 = 1 090); uložené preklady 344, z toho 329 čaká na skrátený anglický originál a 15 sa skracuje samostatne.
