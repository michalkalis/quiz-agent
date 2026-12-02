# #254 — Vzhľad, ktorý nepôsobí ako z AI: pravidlá a dotiahnutie webu, promo a appky

**Triage:** enhancement · in-progress
**Status:** 2026-12-02 prvá dávka rozhodnutá (pravidlá platia, vedľajšie stránky, modrá zdieľaná karta, plná farba vo videu, písmo nechať, farby kategórií podľa appky); founder schválil riešiť všetkých 15 návrhov z rešerše; každú zmenu a návrh chce vidieť a schváliť pred zlúčením.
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
| 254.2 | Audit webu a appky proti pravidlám a katalógu znakov (Impeccable, kontrola pohľadom); výstup len potvrdené nálezy | |
| 254.3 | Nástroje: frontend-design pre prácu na webe; kontrola pohľadom ako povinný krok pri zmene vzhľadu (do pravidiel) | |
| 254.4 | Web: stránky hry, pozvánky a 404 v rovnakom vzhľade ako hlavná stránka | schválené 2026-12-02: nový vzhľad |
| 254.5 | Web: časť „ako to funguje“ s ilustráciami situácií namiesto mriežky krokov | hotové 2026-12-02 (PR #1063): founder vybral farebné karty s obrázkami, všetky štyri kresby schválené, „pozor na padding zhora“ (upravené) |
| 254.6 | Web: sekcia alebo článok o tom, ako vznikajú otázky a ilustrácie | |
| 254.7 | Písmo nadpisov: web Calistoga, appka a videá Rethink Sans; nechať alebo zjednotiť (rozhodnutie foundera) | rozhodnuté 2026-12-02: nechať rozdiel |
| 254.8 | Promo: ukážkové video appky bez žiariacich kruhov, plochá farba kategórie | schválené 2026-12-02: plná farba kategórie („aj svetlý odtieň je ok“); zároveň farby kategórií vo videách zjednotiť podľa appky |
| 254.9 | Promo: ilustrácie z novej sady do videí a karuselov | |
| 254.10 | Promo: vlastný štýl titulkov zapísaný v pravidlách | |
| 254.11 | Promo: snímky v App Store ako príbeh cez celú sadu (pri najbližšej aktualizácii) | |
| 254.12 | Promo: rámik telefónu vo videách, nechať alebo obmedziť (rozhodnutie foundera) | |
| 254.13 | Appka: zdieľaná karta bez farebného prechodu | schválené 2026-12-02: plochá modrá |
| 254.14 | Appka: čitateľnosť pri posuvníku priehľadnosti iOS 27 (len kontrola, oprava ak treba) | |
| 254.15 | Appka: ilustrácie v rovnakom štýle na miestach, kde sú len texty (prázdne stavy, koniec kvízu) | |

## Poradie

1. 254.1 (vizuálne pravidlá), 254.2 (audit) a 254.3 (nástroje a kontrola pohľadom): základ, bez zmeny vzhľadu.
2. Prvá dávka ukážok na schválenie: 254.4 (stránky hry, pozvánky a 404), 254.8 (ukážkové video bez žiary), 254.13 (zdieľaná karta bez prechodu) a rozhodnutie 254.7 (písmo nadpisov); potom 254.5 (ilustrácie v časti „ako to funguje“) a 254.12 (rámik telefónu).
3. Po schválení kód po jednom PR; potom 254.6 (ako vznikajú otázky a ilustrácie), 254.9 (ilustrácie vo videách), 254.10 (štýl titulkov), 254.15 (ilustrácie v appke).
4. 254.11 (snímky v App Store ako príbeh) pri najbližšej aktualizácii App Store, 254.14 (čitateľnosť pri posuvníku priehľadnosti) pri najbližšom prechode appkou na iOS 27.

## Mimo rozsahu

- Zmena schválených obrazoviek appky, farieb, maskota alebo ilustračného štýlu z 12-01.
- Cudzie databázy štýlov (Taste Skill, UI UX Pro Max) a Figma.
