# #266 — Práca cez Projects: founder riadi projekty, nie jednotlivé session

**Triage:** enhancement · in-progress
**Status:** 2026-12-25: fáza 1 hotová až na dva kroky foundera, fáza 2 čaká na jeho odpovede k princípom a na dobehnutie kontroly zručností „verify“. Prístup k Projects founder má.

Návrh, kritický stav nastavenia a čo nepreberať: [`docs/research/2026-12-25-boris-workflow-migration.md`](../research/2026-12-25-boris-workflow-migration.md).

## Cieľ

Founder dá veľké zadanie projektu a číta len prehľad („čaká na teba“, „pripravené na posúdenie“). Session si prácu delia samy. Zlú zmenu zastaví stroj, nie čítanie.

## Rozhodnutia foundera (2026-12-25)

- Fázy 1 a 2 hneď. **Prísne kontroly len pri buildoch do App Store, pri bete a bežných zmenách menej prísne.**
- Pravidlá o riadení agentov (veľkosť úloh, modely, počet pomocníkov, šetrenie tokenov) uvoľniť: „áno, skúsime“.
- Model si agent volí sám.
- Údržbové rutiny bez dozoru: áno. Končia zmenou na schválenie, nikdy zásahom do produkcie.
- Záložnú kópiu súboru s kľúčmi z koreňa repozitára presunúť mimo a zmazať (robí founder, agentovi to blokuje zákaz na `.env*`).

### Rozhodnutia k princípom, ktoré menia hru (2026-12-25)

- **Zmiešaná hra má asi polovicu ľahkých otázok:** 50 % ľahké, 35 % stredné, 15 % ťažké (predtým 40/45/15). Určuje to `MIXED_DIFFICULTY_WEIGHTS` v `apps/quiz-agent/app/retrieval/question_retriever.py`; rovnaký pomer dostáva aj zmiešaná dávka pri generovaní (`prompt_builder.py`, predtým 30/50/20). Keď ľahké dôjdu, hra ide ďalej strednou a server to zapíše (`difficulty_fallback`). Prejaví sa po nasadení oboch serverov.
- Schválené ľahké otázky v siedmich stálych kategóriách (dopočítané zo záznamov behov po 2026-12-22, nie z produkcie): en 337 z 1221, sk 310 z 995, cs 294 z 967, uk 414 z 1078. Pri 5 ľahkých na hru stačia na 67, 62, 58 a 82 hier bez opakovania. Najtenšie pri hre z jednej kategórie: en história 28, sk a uk film a hudba 32 a 38, cs film a hudba a šport po 34.
- **Veľmi známe svety aj v zmiešanej hre: zatiaľ neurobené**, treba výber otázok a rozhodnutie, ktoré svety; podrobnosti v [#242 — extra kategórie](issue-242-extra-categories-rotation.md), časť Otvorené.

## Čo sa na pláne Ultra nedá (overené v dokumentácii 2026-12-25)

- Tag v Slacku, Claude Ship (automatické schvaľovanie a opravovanie zmien ako služba) a vlastné stroje ako cloudové prostredie sú len pre Team a Enterprise.
- Cloud je Linux. iOS beží ako vlákno projektu na Macu cez vzdialené ovládanie; Mac musí byť zapnutý.
- Cloudové vlákno projektu vidí len repozitár: žiadna pamäť agenta, žiadne nastavenia a háčiky z Macu.

## Fázy

- [~] **Fáza 1: kontroly a pravidlá**
  - [x] 266.1 pravidlá: uvoľnené riadenie agentov, rutiny, zásada prísnej brány len pre App Store, preč so zmienkami o Fly (PR #1316)
  - [x] 266.2 bezpečnostná kontrola zelená (PR #1318). Zelená vďaka dočasnej výnimke: knižnica na obrázky nemá opravenú verziu a jej chybnú časť nepoužívame. Keď vyjde nová verzia, zdvihnúť a výnimku zmazať.
  - [x] 266.3 build do App Store neprejde bez celej sady zelených kontrol; beta ostáva ľahká (PR #1317). Naostro pobeží prvýkrát pri najbližšom builde. Vetva rýchlej opravy zo staršieho vydania bránu nemá, treba ju tam preniesť.
  - [x] 266.4 upratané: 37 pracovných kópií, 239 vetiev, 15 starých otvorených zmien (8 zatvorených, 5 zlúčených), zoznam úloh zo 103 rozpracovaných na 10 (PR #1321), mŕtve kroky a súbory Fly preč (PR #1324)
  - [ ] 266.5 strážne pravidlá auto mode: founder spustí `/auto-mode-setup` (agent si ich neprepisuje sám)
  - [x] 266.9 odkazy na hodnotenie otázok: vlastný tajný kód, platnosť 14 dní, po uzavretí kola nefungujú (PR #1322, nasadené 2026-12-25, šesť uniknutých odkazov overene mŕtvych)
  - [x] 266.10 osobné údaje a súkromné odkazy preč z aktuálnych súborov verejného repozitára (PR #1323)
  - [x] 266.11 kontaktná adresa v odchádzajúcich požiadavkách servera je adresa produktu (PR #1326; founder 2026-12-25); k hráčom pôjde s najbližším nasadením servera
- [x] **Fáza 2: znalosti do repozitára**
  - [x] 266.6 `docs/PRODUCT.md`, `docs/DESIGN.md`, `docs/SECURITY.md` schválené founderom a zlúčené (PR #1319); odkazuje na ne `CLAUDE.md`
  - [x] 266.7 zručnosť „verify“ pre každú časť a prípravný skript pre cloud (PR #1320). Server a web vyskúšané naostro; iOS a generovanie otázok len skontrolované proti existujúcim skriptom. V skutočnom projekte zatiaľ nevyskúšané; príprava prostredia trvá 4 až 5 minút, hranica pre uloženie do medzipamäte je asi 5 minút. Návod: [`docs/setup/claude-projects.md`](../setup/claude-projects.md)
  - [x] 266.8 záloha pamäte agenta beží každý večer sama (`~/.claude/scripts/memory-backup.sh`, launchd `com.agent.memory-backup`)
- [~] **Fáza 3: projekt „Trubbo“** — inštrukcie v [`docs/setup/claude-project-instructions.md`](../setup/claude-project-instructions.md), návod na prostredie v [`docs/setup/claude-projects.md`](../setup/claude-projects.md); server, web, otázky a dokumenty v cloude, iOS a generovanie z predplatného ako vlákno na Macu; najprv jedna malá skutočná úloha, potom jedna veľká. Projekt a cloudové prostredie zakladá founder (agent to za neho spraviť nemôže).
- [ ] **Fáza 4: údržbové rutiny** — kandidáti podľa toho, čo sa našlo: plánované úlohy, ktoré sú červené dlhšie než deň, upozornenia na zraniteľné knižnice, čistenie disku servera, nestabilné iOS testy, čas iOS kontroly, mŕtvy kód, zastarané pravidlá a dokumenty, upratovanie vetiev
- [ ] **Fáza 5: väčšie zadania** — až keď fázy 1 až 3 držia

## Rozhodnutia foundera pri schvaľovaní princípov (2026-12-25)

Platné znenie je v [`docs/PRODUCT.md`](../PRODUCT.md). Čo z nich vzniklo ako práca:

- Zmiešaná hra podáva asi polovicu ľahkých otázok: 50 / 35 / 15 namiesto 40 / 45 / 15, rovnaký pomer dostalo zadanie pre generovanie zmiešaných dávok (PR #1328). Zlúčené, čaká na súhlas s nasadením servera.
- Veľmi známe svety v zmiešanej hre: nič ich nevylučuje, len takmer neexistujú. Treba zoznam svetov od foundera a asi 10 až 15 ľahkých otázok na svet a jazyk; zapísané v [#242 — extra kategórie](issue-242-extra-categories-rotation.md).
- Repozitár ostáva verejný a čistý, adresa v gite ostáva.

## Nájdené a opravené popri práci (2026-12-25)

- Uchovávanie nočných záloh databázy: chyba v mazaní starých záloh opravená v repozitári záloh, ručný beh overil, že nová záloha ostáva.
- Disk produkčného servera uvoľnený; pravidelné čistenie patrí medzi údržbové rutiny.
- Repozitár: founder rozhodol „ostáva verejný a čistí sa“; či prejsť na súkromný, je na jeho rozhodnutí (stránka s overením nákladov).
- Otvorené bezpečnostné poznámky sa do verejného repozitára nezapisujú; vedie ich agent v súkromnej pamäti.

## Čo nerobiť

- Neprestať čítať session skôr, než brána pre App Store drží.
- Nedávať produkčné kľúče do cloudového prostredia; nasadenie ostáva cez postup v GitHube.
- Nezávislá kontrola faktov pri otázkach ostáva (Borisovo „nepoužívam oddelených overovateľov“ je o kóde).
- Rutiny nemenia správanie appky a nemíňajú platené služby.
- Starý spôsob beží, kým nový neprejde jednou veľkou úlohou; potom odovzdávacie dokumenty a ručné pracovné kópie končia.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#266 — Práca cez Projects: founder riadi projekty, nie jednotlivé session** (founder 2026-12-25) — podľa vlákna Borisa Chernyho; fázy 1 a 2 bežia (pravidlá uvoľnené, bezpečnostná kontrola, prísna brána len pre App Store, tri dokumenty s princípmi, zručnosti „verify“, príprava cloudu); potom projekt „Trubbo“ a údržbové rutiny. Plán: [#266](../issues/issue-266-projects-workflow.md)
