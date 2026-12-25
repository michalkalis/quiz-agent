# #266 — Práca cez Projects: founder riadi projekty, nie jednotlivé session

**Triage:** enhancement · in-progress
**Status:** 2026-12-25: pravidlá uvoľnené (PR #1316). V kontrole je prísna brána len pre App Store (PR #1317), návody na overenie zmien (PR #1320) a tri dokumenty s princípmi (PR #1319). Potom projekt „Trubbo“ a údržbové rutiny. · Staršie: 2026-12-25: founder schválil prechod podľa vlákna Borisa Chernyho. Fázy 1 a 2 bežia, prístup k Projects founder má.

Návrh, kritický stav nastavenia a čo nepreberať: [`docs/research/2026-12-25-boris-workflow-migration.md`](../research/2026-12-25-boris-workflow-migration.md).

## Cieľ

Founder dá veľké zadanie projektu a číta len prehľad („čaká na teba“, „pripravené na posúdenie“). Session si prácu delia samy. Zlú zmenu zastaví stroj, nie čítanie.

## Rozhodnutia foundera (2026-12-25)

- Fázy 1 a 2 hneď. **Prísne kontroly len pri buildoch do App Store, pri bete a bežných zmenách menej prísne.**
- Pravidlá o riadení agentov (veľkosť úloh, modely, počet pomocníkov, šetrenie tokenov) uvoľniť: „áno, skúsime“.
- Model si agent volí sám.
- Údržbové rutiny bez dozoru: áno. Končia zmenou na schválenie, nikdy zásahom do produkcie.
- Záložnú kópiu súboru s kľúčmi z koreňa repozitára presunúť mimo a zmazať (robí founder, agentovi to blokuje zákaz na `.env*`).

## Čo sa na pláne Ultra nedá (overené v dokumentácii 2026-12-25)

- Tag v Slacku, Claude Ship (automatické schvaľovanie a opravovanie zmien ako služba) a vlastné stroje ako cloudové prostredie sú len pre Team a Enterprise.
- Cloud je Linux. iOS beží ako vlákno projektu na Macu cez vzdialené ovládanie; Mac musí byť zapnutý.
- Cloudové vlákno projektu vidí len repozitár: žiadna pamäť agenta, žiadne nastavenia a háčiky z Macu.

## Fázy

- [~] **Fáza 1: kontroly a pravidlá**
  - [~] 266.1 pravidlá: uvoľnené riadenie agentov, rutiny, zásada prísnej brány len pre App Store, preč so zmienkami o Fly a starou adresou servera
  - [~] 266.2 bezpečnostná kontrola späť na zeleno (zraniteľné knižnice servera)
  - [~] 266.3 build do App Store neprejde bez celej sady zelených kontrol; beta ostáva ľahká
  - [~] 266.4 upratať pracovné kópie, vetvy, staré otvorené zmeny a zoznam úloh (zoznam úloh hotový 2026-12-25)
  - [ ] 266.5 strážne pravidlá auto mode prepísať z Fly na Hetzner (nastavenie na Macu, nie v repozitári)
- [~] **Fáza 2: znalosti do repozitára**
  - [~] 266.6 `docs/PRODUCT.md`, `docs/DESIGN.md`, `docs/SECURITY.md` z pamäte agenta; founder schvaľuje pred zlúčením
  - [~] 266.7 zručnosť „verify“ pre každú časť (server, iOS, otázky, web) a prípravný skript pre cloud
  - [ ] 266.8 záloha pamäte agenta automaticky (posledná je zo 4. 11.)
- [ ] **Fáza 3: projekt „Trubbo“** — krátke inštrukcie, server, web, otázky a dokumenty v cloude, iOS a generovanie z predplatného ako vlákno na Macu; najprv jedna malá skutočná úloha, potom jedna veľká
- [ ] **Fáza 4: údržbové rutiny** — nestabilné iOS testy, čas iOS kontroly ako stály cieľ, zraniteľné knižnice, mŕtvy kód, zastarané pravidlá a dokumenty, upratovanie vetiev
- [ ] **Fáza 5: väčšie zadania** — až keď fázy 1 až 3 držia

## Čo nerobiť

- Neprestať čítať session skôr, než brána pre App Store drží.
- Nedávať produkčné kľúče do cloudového prostredia; nasadenie ostáva cez postup v GitHube.
- Nezávislá kontrola faktov pri otázkach ostáva (Borisovo „nepoužívam oddelených overovateľov“ je o kóde).
- Rutiny nemenia správanie appky a nemíňajú platené služby.
- Starý spôsob beží, kým nový neprejde jednou veľkou úlohou; potom odovzdávacie dokumenty a ručné pracovné kópie končia.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#266 — Práca cez Projects: founder riadi projekty, nie jednotlivé session** (founder 2026-12-25) — podľa vlákna Borisa Chernyho; fázy 1 a 2 bežia (pravidlá uvoľnené, bezpečnostná kontrola, prísna brána len pre App Store, tri dokumenty s princípmi, zručnosti „verify“, príprava cloudu); potom projekt „Trubbo“ a údržbové rutiny. Plán: [#266](../issues/issue-266-projects-workflow.md)
