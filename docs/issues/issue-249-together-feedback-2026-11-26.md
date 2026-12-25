# #249 — Hra spolu a zdieľanie: poznámky z testu 2026-11-26

**Triage:** enhancement · done
**Status:** 2026-12-25: všetko zlúčené, founder otestoval 2026-11-27: „zdá sa byť OK“. Predošlé označenie: enhancement · in-progress (všetko rozhodnuté 2026-11-26, stavia sa)
**Founder:** 2026-11-26, test hry spolu + solo obrazoviek (TF 1.3) · stránka /decide session quiz-agent-cf
**Nadväzuje:** #212 — hra spolu v jednej miestnosti, #230 — hra spolu na diaľku, #232 — zdieľanie kvízu odkazom, #242 — extra kategórie, #205 — denná výzva

## Poznámky foundera (skrátene)

1. „Kategórie z Úvodu“ v okne „Čo hráme“ nie je pre bežného hráča jasné → výber kategórií priamo v okne, zvislý zoznam.
2. Čas na odpoveď v hre spolu je nevýrazný → ako v hre sám alebo pod otázkou; návrhy.
3. V hre spolu sa nedá dať pauza → má sa dať.
4. Hosť (najmä na diaľku) chce počuť otázky a vedieť si čítanie zapnúť/vypnúť.
5. Odpoveď hlasom v hre spolu znova otvoriť, so zapnutím/vypnutím; rozpísaná odpoveď sa pri konci času má odoslať sama.
6. Výber kategórií (mriežka) → jednoduchý zvislý zoznam; štítok „Nové do 22. 12.“ sporný.
7. Pri A až D je málo miesta, zbytočne veľká medzera medzi otázkou a možnosťami.
8. Bežný kvíz sa nedá zdieľať? (bolo ukončené skôr → zdieľanie zámerne chýba)
9. Zdieľanie dennej výzvy príde ako .txt → rešerš, čo posielať.

## Rozhodnuté (robí sa hneď)

- 1, 6 (zoznam), 7, 5b (rozpísaná odpoveď sa pri konci času odošle; server má 2 s rezervu).

## Rozhodnutia foundera 2026-11-26 (stránka /decide, session quiz-agent-cf)

- **2 čas:** pásik pod otázkou ako v hre sám.
- **3 pauza:** len hostiteľ; „pozor na správne umiestnenie tlačidla, ideálne ako u single hry“.
- **4 čítanie u hosťa:** predvolene podľa siete (na diaľku zapnuté, v tej istej sieti vypnuté), reproduktor ako v hre sám u každého hráča.
- **5 hlas:** mikrofón pre všetkých, vždy zapnutý (bez nastavenia); „tlačidlá ako u single módu, nech sa zbytočne nemení layout“. Prepis rovnakou cestou ako v hre sám (prepis na serveri, malý náklad za odpoveď), nie v telefóne: tá je overená na odpovede, rozpoznávanie v telefóne slúži len na povely.
- **6 štítok:** drobný sivý riadok „Nová · do …“. Dátum ide zo servera: keď kategória po 22. 12. ostáva (founder: napr. Harry Potter nemusí zmiznúť), dátum sa posunie; rozhodnutie o pokračovaní je v #242 (krok 242.6, pred 23. 12.).
- **9 zdieľanie dennej výzvy:** text + odkaz s obrázkovým náhľadom; „B je ale krajšie“ → náhľad odkazu = pekná karta so skóre v štýle B.
- **8:** zdieľať len dohrané kolo (bez zmeny).

## Zistenia

- Čas v hre spolu riadi server (koniec = začiatok + čas na rozmyslenie + navyše); pauza dnes len po odhalení (hostiteľ, „Zostaň“).
- Hosť: čítanie predvolene zapnuté pri odkaze, vypnuté pri QR/wifi; prepína ho len ikonka na karte otázky.
- Hlas v hre spolu nie je postavený (nastavenie hostiteľa existuje len v modeli, nikde sa nepoužíva).
- Denná výzva zdieľa obyčajný text (✅❌ + odkaz) s náhľadom odkazu; .txt robí prijímajúca appka. Rešerš: text + samostatný odkaz s obrázkom so skóre (Open Graph), obrázok ako druhá možnosť pre Stories.

## Kroky

| # | Čo | Stav |
|---|---|---|
| 249.1 | Výber kategórií: zvislý zoznam (solo) + priamo v okne „Čo hráme“ | [x] PR #1000 |
| 249.2 | A až D: menšia medzera otázka ↔ možnosti | [x] PR #1006 |
| 249.3 | Hra spolu: rozpísaná odpoveď sa pošle pri konci času | [x] PR #998 |
| 249.4 | Hra spolu, horná lišta ako v hre sám: reproduktor u každého, pauza hostiteľa aj počas otázky (server zastaví spoločný čas), čítanie u hosťa predvolene podľa siete | [x] PR #1005, server nasadený 2026-11-26 |
| 249.5 | Hra spolu, spodok ako v hre sám: tlačidlá odpovede (hlas + písanie), čas ako pásik pod otázkou; prepis hlasu na serveri (`POST /rooms/{id}/answer/voice`: čas sa ráta pri prijatí nahrávky, otázka počká na prepis; bez mesačného limitu hlasových odpovedí, len denné stropy ako solo); nahrávka končí pri tichu ako v hre sám | [x] PR #1007, server nasadený 2026-11-26 |
| 249.6 | Denná výzva: text + samostatný odkaz, náhľad odkazu = karta so skóre | [x] PR #1004, server nasadený 2026-11-26; na telefóne overiť otvorenie odkazu a náhľady v iMessage/WhatsApp |

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#249 — Hra spolu a zdieľanie: poznámky z testu 2026-11-26** (founder) — všetko zlúčené a server nasadený 2026-11-26 (zoznam kategórií, medzera A až D, rozpísaná odpoveď, horná lišta + pauza hostiteľa, odpoveď hlasom v hre spolu, denná výzva ako text + odkaz s kartou); founder otestoval 2026-11-27 v TF 1.3 (94): „zdá sa byť OK“; drobné poznámky pošle neskôr — [plán](../issues/issue-249-together-feedback-2026-11-26.md)
