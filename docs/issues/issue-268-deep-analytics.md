# #268 — Hĺbková analytika: cesta hráča od inštalácie po nákup

**Triage:** enhancement · in-progress
**Status:** 2026-12-28: prehľad je hotový a prvý raz vyhodnotený na živých údajoch. Čaká sa na rozhodnutie foundera, čo zmeniť v prvom kvíze.
**Súvisí:** #51 — produktová analytika (zber udalostí), [zoznam udalostí](../product/analytics-events.md), [medzery z 2026-12-02](../research/analytics-gaps-2026-12-02.md)

## Cieľ

Founder 2026-12-28: „aj analytiku spraviť brutálnu (ako napríklad Duolingo rieši, do hĺbky)“. Chce vidieť celú cestu hráča a z nej vedieť, čo zlepšiť. Bez nákladov.

## Zistenie

Zbierame dosť (asi 80 druhov udalostí), ale nikto to nečítal: existovali len ručné dotazy. Chýbala vyhodnocovacia časť, nie meranie. Preto najprv prehľad, nové udalosti až tam, kde prehľad narazí na otázku bez odpovede.

## Ako to robí Duolingo a čo sme prevzali

- Každý hráč je v každom období v jednom stave: nový, stály, vrátil sa po pauze, vrátil sa po dlhej dobe, alebo práve nehrá ([model rastu](https://blog.duolingo.com/growth-model-duolingo/)).
- Meria sa, aká časť hráčov z každého stavu hrá aj nabudúce, a výpočtom sa zistí, zlepšenie ktorého čísla pridá najviac hrajúcich. Duolingu vyšli stáli hráči, asi päťkrát silnejší než druhá možnosť ([Lenny's Newsletter](https://www.lennysnewsletter.com/p/how-duolingo-reignited-user-growth)).
- **Rozdiel u nás:** Trubbo nie je denná povinnosť a princípy zakazujú sériu, o ktorú sa dá prísť, aj upozornenia. Hlavný pohľad je preto týždenný, denný je vedľajší. Preberáme meranie, nie nátlak.

## Čo prehľad ukazuje

`apps/quiz-agent/app/analytics/journey/`, spúšťa sa `scripts/player_journey_report.py OUT.html [--audience store|testers|all]`.

1. Od prvého otvorenia po návrat, aj podľa jazyka a verzie
2. Poslední hráči jeden po druhom, bez id (kým je ich málo, povie to viac než percentá)
3. Kto hrá každý týždeň (stavy hráčov) a čo by najviac pomohlo
4. Návraty po 1, 7 a 30 dňoch a podľa týždňa prvého kvízu
5. Čo v prvý deň súvisí s návratom
6. Úplne prvá otázka, ako dopadnú otázky (vypršaný čas oddelene od preskočenia) a kde sa kvíz končí
7. Hlas na prvý raz, limity, ponuky a nákupy
8. Otázky, pri ktorých štítok obťažnosti nesedí

## Pravidlá čísel

- Hráč = bez testerov. Jedna udalosť z TestFlightu alebo skúšobný nákup (kontrola Apple) vyradí hráča natrvalo. Hráči zo starých verzií bez údaja o kanáli sa nerátajú a ich počet je v päte.
- Prihlásenie cez Apple nemení hráča: anonymné id sa spájajú s účtom.
- Do návratov sa rátajú len hráči, ktorí mali čas vrátiť sa.
- Pod 20 prípadov sa číslo označí a nevyvodzuje sa z neho záver.
- „Hrať“ = odpovedať aspoň na jednu otázku.

## Súkromie

Nič nové sa nezbiera, zásady ani údaje v App Store sa nemenia („štatistiky používania, aby sme mohli appku zlepšovať“). Stránka obsahuje len súčty, žiadne id. **Čísla sú obchodné údaje a repozitár je verejný:** stránka ani jej hodnoty nepatria do gitu, PR ani do verejných logov Actions.

## Úlohy

- [x] **268.1** Prehľad cesty hráča s testami.
- [x] **268.2** Prvé spustenie na živých údajoch a vyhodnotenie. Výsledky sú len v súkromnom prehľade.
- [x] **268.3** Doplniť udalosti len tam, kde prehľad nevie odpovedať. Zatiaľ netreba žiadnu: chýba počet hráčov, nie druhy udalostí.
- [ ] **268.4** Pravidelné obnovovanie (spôsob rozhodne founder).
- [ ] **268.5** Prvý kvíz nového hráča podľa rozhodnutia foundera a porovnanie pred a po. Rozhodol 2026-12-29: na úvod dve ľahké otázky akéhokoľvek typu, potom bežný mix. Hotové a nasadené; zostáva porovnanie pred a po, keď pribudnú noví hráči.
