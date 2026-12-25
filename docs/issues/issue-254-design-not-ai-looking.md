# #254 — Vzhľad, ktorý nepôsobí ako z AI: pravidlá a dotiahnutie webu, promo a appky

**Triage:** enhancement · ready-for-agent
**Status:** 2026-12-25: web, videá a kresby hotové. Ostáva prejsť appku proti pravidlám a čitateľnosť pri priehľadnosti iOS 27. Predošlé označenie: enhancement · in-progress · Staršie: 2026-12-02 prvá dávka rozhodnutá a zlúčená (pravidlá platia, vedľajšie stránky, modrá zdieľaná karta, plná farba vo videu, písmo nechať, farby kategórií podľa appky); tretia dávka rozhodnutá (samostatná stránka o vzniku otázok, rámik telefónu ostáva, kresba na úvodnej karte videa, štýl titulkov zapísaný, štyri kresby v appke); founder schválil riešiť všetkých 15 návrhov z rešerše; každú zmenu a návrh chce vidieť a schváliť pred zlúčením.
**Zdroj:** [rešerš](../research/design-bez-ai-vzhladu-2026-12-02.md) (PR #1058), founder 2026-12-02: „za mňa môžeš asi každý návrh riešiť, všetky zmeny/návrhy chcem pozrieť a schváliť“.

## Cieľ

Web, promo a appka majú jeden rukopis a nič z toho nepôsobí ako vygenerované. Schválené dizajny sa neprerábajú: ide o písané pravidlá pre budúcu prácu, zjednotenie okrajov a pár konkrétnych opráv.

## Ako sa schvaľuje

- Každá viditeľná zmena ide najprv ako ukážka „pred a po“ (prípadne varianty) na rozhodovaciu stránku `/decide`. Kód sa zlučuje až po founderovom áno.
- Pravidlá (254.1) platia ako záväzné až po schválení; dovtedy sú návrh.
- Jeden PR na jednu ucelenú zmenu.

## Kroky

| Krok | Čo | Stav |
|---|---|---|
| 254.1 | Vizuálne pravidlá Trubbo: jeden súbor `docs/design/visual-style.md` vedľa pravidiel pre texty; zapisuje len to, čo je už rozhodnuté, plus zoznam zakázaných znakov s dôvodom | schválené 2026-12-02: „áno, celé“, zoznam „nikdy“ nebrať striktne (v pravidlách ako predvolené, nie zákaz) |
| 254.2 | Audit webu a appky proti pravidlám a katalógu znakov (Impeccable, kontrola pohľadom); výstup len potvrdené nálezy | web hotový 2026-12-02: žiadny znak z katalógu, jediný nález biely text na fialovej s kontrastom 4,4:1 (neopravené); appka ešte nie |
| 254.3 | Nástroje: frontend-design pre prácu na webe; kontrola pohľadom ako povinný krok pri zmene vzhľadu (do pravidiel) | |
| 254.4 | Web: stránky hry, pozvánky a 404 v rovnakom vzhľade ako hlavná stránka | hotové 2026-12-02 (PR #1064): nový vzhľad, na webe |
| 254.5 | Web: časť „ako to funguje“ s ilustráciami situácií namiesto mriežky krokov | hotové 2026-12-02 (PR #1063): founder vybral farebné karty s obrázkami, všetky štyri kresby schválené, „pozor na padding zhora“ (upravené) |
| 254.6 | Web: sekcia alebo článok o tom, ako vznikajú otázky a ilustrácie | rozhodnuté 2026-12-02: samostatná stránka len o otázkach (bez časti o kresbách), odkaz v pätičke; krok o schvaľovaní prepísať (do App Store idú len otázky, ktoré prešli všetkými kontrolami; founder hodnotí časť otázok kvôli zlepšovaniu postupu); spätná väzba k otázkam aj vo verzii z App Store sa navrhuje zvlášť; 2026-12-07 founder: veta o testeroch v bete preč (nové otázky testeri vopred nehrajú), founder hodnotí len občas malú časť; stránka v PR #1075 |
| 254.7 | Písmo nadpisov: web Calistoga, appka a videá Rethink Sans; nechať alebo zjednotiť (rozhodnutie foundera) | rozhodnuté 2026-12-02: nechať rozdiel |
| 254.8 | Promo: ukážkové video appky bez žiariacich kruhov, plochá farba kategórie | hotové 2026-12-02 (PR #1065, farby kategórií podľa appky PR #1066): plná farba kategórie („aj svetlý odtieň je ok“); telefón bez tieňa, bublina hráča biela |
| 254.9 | Promo: ilustrácie z novej sady do videí a karuselov | rozhodnuté 2026-12-02: kresba len na úvodnej karte videa, vycentrovať podľa vizuálnej váhy (viac doprava); v karuseli ostáva Trubbo; hotové 2026-12-07 (PR #1076): founder schválil posun kresby domčeka doprava |
| 254.10 | Promo: vlastný štýl titulkov zapísaný v pravidlách | rozhodnuté 2026-12-02: dnešný štýl zapísaný ako pravidlo 34 |
| 254.11 | Promo: snímky v App Store ako príbeh cez celú sadu (pri najbližšej aktualizácii) | |
| 254.12 | Promo: rámik telefónu vo videách, nechať alebo obmedziť (rozhodnutie foundera) | rozhodnuté 2026-12-02: rámik ostáva celý čas ako dnes |
| 254.13 | Appka: zdieľaná karta bez farebného prechodu | hotové 2026-12-02 (PR #1067): plochá modrá v appke aj na serveri; v appke od ďalšieho buildu |
| 254.14 | Appka: čitateľnosť pri posuvníku priehľadnosti iOS 27 (len kontrola, oprava ak treba) | |
| 254.15 | Appka: ilustrácie v rovnakom štýle na miestach, kde sú len texty (prázdne stavy, koniec kvízu) | schválené 2026-12-02: všetky štyri kresby (žiadne balíčky, prihlásenie, balíčky sa nenačítali, kvíz ešte nikto nedokončil) |

## Poradie

1. 254.1 (vizuálne pravidlá), 254.2 (audit) a 254.3 (nástroje a kontrola pohľadom): základ, bez zmeny vzhľadu.
2. Prvá dávka ukážok na schválenie: 254.4 (stránky hry, pozvánky a 404), 254.8 (ukážkové video bez žiary), 254.13 (zdieľaná karta bez prechodu) a rozhodnutie 254.7 (písmo nadpisov); potom 254.5 (ilustrácie v časti „ako to funguje“) a 254.12 (rámik telefónu).
3. Po schválení kód po jednom PR; potom 254.6 (ako vznikajú otázky a ilustrácie), 254.9 (ilustrácie vo videách), 254.10 (štýl titulkov), 254.15 (ilustrácie v appke).
4. 254.11 (snímky v App Store ako príbeh) pri najbližšej aktualizácii App Store, 254.14 (čitateľnosť pri posuvníku priehľadnosti) pri najbližšom prechode appkou na iOS 27.

## Mimo rozsahu

- Zmena schválených obrazoviek appky, farieb, maskota alebo ilustračného štýlu z 12-01.
- Cudzie databázy štýlov (Taste Skill, UI UX Pro Max) a Figma.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#254 — Vzhľad, ktorý nepôsobí ako z AI: pravidlá a dotiahnutie webu, promo a appky** (founder 2026-12-02) — 15 návrhov z rešerše schválených na riešenie, každú zmenu founder vidí a schvaľuje vopred; hotové: vizuálne pravidlá, stránky hry a pozvánky, kroky s kresbami, video na plnej farbe, modrá zdieľaná karta; rozhodnuté 12-02 a v práci: stránka o vzniku otázok, kresba na úvodnej karte videa, štyri kresby v appke; rámik telefónu ostáva — [plán](../issues/issue-254-design-not-ai-looking.md) · [rešerš](../research/design-bez-ai-vzhladu-2026-12-02.md)
