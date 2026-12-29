# #261 — Priame, jednoduché otázky

**Triage:** enhancement · in-progress
**Status:** 2026-12-29: v produkcii sú dve dávky skrátených otázok, [prvá](../testing/runs/shorten-week1-2026-12-26/README.md) (394) a [druhá](../testing/runs/shorten-week2-2026-12-28/README.md) (677), a všetky sporné otázky z prvej sú opravené. Pravidlo „priamo, bez ozdôb“ je v zadaniach pre písanie (nasadené) a v hre je prepísaných ďalších [2 652 otázok](../testing/runs/direct-apply-2026-12-29/README.md); 369 ostáva po starom a 13 s rozporom vo faktoch je stiahnutých z App Store ([audit](../testing/runs/direct-questions-2026-12-29/README.md)).
**Zdroj:** founder 2026-12-13 (pripomienky testerov): otázky sú písané komplikovane, pred otázkou býva príbeh alebo zaujímavosť. „Čím jednoduchšia otázka, tým lepšie.“ Nové ukrajinské otázky už v tomto štýle.

## Stav (merané 2026-12-13 na vzorkách z repozitára, nie na celej produkcii)

- Otázka má v strede 23 až 25 slov, desatina nad 31 až 37. Dve a viac viet: en 49 %, sk 80 %, uk 99 %.
- Dĺžku otázky pre dospelých nič neobmedzuje. Zadania pre generovanie tlačia opačne: „skryté odhalenie“, prekvapenie, oporné body v texte otázky, voľnosť tvaru. Pravidlo krátkej otázky je len mäkké a v týždennom behu vypnuté.
- Nástroj na hromadné skrátenie otázok neexistuje. Bezpečný zápis zmeneného textu existuje (#238 — kontrolné brány otázok): zmena textu vráti otázku na kontrolu a preklady označí ako zastarané.
- Príklad: „Štvrtá séria seriálu Stranger Things v roku 2022 vrátila na vrchol svetových rebríčkov pieseň Running Up That Hill z roku 1985. Ktorá britská speváčka ju pôvodne naspievala?“ → „Ktorá speváčka naspievala pieseň Running Up That Hill?“

## Cieľ

Otázka je väčšinou jedna priama veta, ktorú hráč pochopí na jedno počutie. Zaujímavosť je vo vysvetlení po odpovedi.

## Rozhodnutia foundera (2026-12-13)

1. **Štýl: „väčšinou priamo, občas s príbehom“.** Asi štyri z piatich otázok sú jedna priama veta (cieľ do 15 slov, strop 18). Asi jedna z piatich smie mať pre pestrosť krátky kontext a otázku: najviac dve krátke vety, spolu do 22 slov, kontext len ak bez neho otázka nie je zaujímavá alebo jednoznačná; nikdy druhá zaujímavosť ani zoznam rokov.
2. **Platí pre všetky NOVÉ otázky vo všetkých jazykoch** odteraz, týždenný beh aj predplatné.
3. **Existujúce otázky prepísať všetky, od najdlhších.** Dlhé otázky vypadnú z App Store verzie, kým nie sú skrátené a znova skontrolované.
4. **500 nových ukrajinských otázok** podľa nového pravidla.
5. **Hranica dlhej otázky: teraz 30 slov, potom postupne prísnejšie** (cieľ: jedna veta do 18 slov alebo dve vety spolu do 22). Text otázky nad hranicou (slová = medzerami oddelené časti textu otázky, bez možností) vypadne z App Store verzie; skrátené otázky sa vracajú, keď prejdú kontrolami. Merané 2026-12-13 (schválené texty pre dospelých): en 1 852 → 1 314, sk 1 667 → 1 289, cs 1 653 → 1 328, uk 300 → 271; pod 30 otázok padne len uk jedlo (19 z 20).

## Priamo, bez ozdôb a nič nepravdivé (founder 2026-12-29)

- Platí pre všetky nové otázky, znenie je v `docs/PRODUCT.md` (časť Questions). Krátky kontext ostáva len tam, kde bez neho otázka nemá jednu správnu odpoveď alebo sa jej nedá rozumieť.
- **Schválené 2026-12-29:** (1) prepísať všetky ozdobené otázky v hre (3 116), hotové: 2 632 prepísaných, 402 po starom; (2) 12 zvukových otázok, hotové; (3) pravidlo aj v zadaniach pre automatické písanie, detské otázky a skracovanie: [porovnanie naslepo](../testing/runs/direct-prompt-compare-2026-12-29/README.md) dopadlo nie horšie (ozdobených 16 % → 8 %), verzia pravidla `2026-12-29`.

## Zadržanie dlhých otázok (rozhodnutie 5)

Skript `apps/quiz-pack-api/scripts/hold_overlong_questions.py` (jadro `app/corpus/overlong_hold.py`), bez novej migrácie:
- **Otázka** (en aj natívna sk/cs/uk): `approved → pending_review`, v `approval_revoked` záznam `overlong_hold` (dôvod „overlong, awaiting shortening“, kto, kedy, pôvodný odtlačok schválenia a predchádzajúci záznam). App Store ju nehrá, TestFlight áno (ako každú `pending_review`).
- **Preklad sk/cs:** `approved → pending`, záznam vo `verification.overlong_hold`, jazyk vypadne z `approved_languages`. Nehrá ho App Store ani TestFlight; `translate_corpus verify` ho preskočí.
- **Po textoch:** dlhý anglický originál sa zadrží sám, jeho krátke preklady ostanú schválené, ale App Store ich nedostane, kým originál nie je `approved` (hra číta stav originálu). Dlhý preklad krátkeho originálu sa zadrží sám; App Store sk/cs potom dostane originál cez preklad za behu, ako každú anglickú otázku bez uloženého prekladu.
- Detské a rodinné otázky a balíky sa nikdy neberú. Opakované spustenie nič nezmení; pri prísnejšej hranici pribudnú len nové texty.
- Postup: `--dry-run` (predvolené, len čítanie) → `--applied-by <kto> --execute`. Späť: `--release` (náhľad) → `--release --execute` vráti presne pôvodný stav, ale len texty nezmenené od zadržania; skrátený text sa vracia cez brány #238, nie cez `--release`.

Prekvapenie ostáva vo výbere faktu a vo vysvetlení, nie v znení otázky: hodnotiaca rubrika už netrestá priamu otázku, trestá príbeh pred otázkou (krok 3).

## Kroky

1. ✅ **Režim priamej otázky za prepínačom** (PR #1214, `GEN_PLAIN_STEM`): jedno pravidlo pre všetky dospelé cesty generovania, pevný strop dĺžky, test, že vypnutý prepínač nič nemení.
2. ✅ **Ukážka: 28 ukrajinských otázok** z predplatného, bez importu (`docs/testing/runs/uk-plain-pilot-2026-12-13/`): medián 9 slov, žiadna otázka s dvoma vetami.
3. ✅ **Pravidlo podľa rozhodnutia 1, predvolene zapnuté** (PR `feat/261-plain-questions-default`):
   - zadanie: mix štyri z piatich priamo, jedna z piatich s krátkym kontextom (verzia pravidla `2026-12-13b`);
   - strážca: jedna veta do 18 slov alebo dve vety spolu do 22 slov, inak zahodiť; kontextové otázky najviac 30 % dávky (aspoň jedna), nadbytočné zahodí ScoringStage a doplnenie ich vygeneruje znova;
   - zapnuté pre všetky dospelé cesty a jazyky, týždenný beh ho má pripnuté (`fresh_pins`); `GEN_PLAIN_STEM=0` je vypínač;
   - detské zadanie a otvorená hádanková časť (asi 4 % dospelej objednávky, hádanka potrebuje úvod) ostávajú bez pravidla;
   - rubrika (`question_critique_v2.md`, `multi_model_scorer`): prekvapenie sa hodnotí podľa faktu a vysvetlenia, priama otázka nie je chyba, príbeh pred otázkou je výplň.
4. ✅ Dávka 500 ukrajinských otázok z predplatného, slabé kategórie prvé (geografia 19, jedlo 22, zábava 23), import cez kontrolné brány. **Nahraté do produkcie 13. a 14. 12.** Stav 29. 12.: 266 schválených, 155 čaká (len beta), 84 vyradených ako slabé. (`docs/testing/runs/uk-plain-500-2026-12-13/`): ostalo 505 z 590 vyrobených, 30 % s výberom možností, medián 9 slov. Šesť redaktorov otvorilo zdroj pri 372 otázkach a našlo 55 vecných chýb, väčšinou vo vysvetlení; druhé kolo piatich redaktorov overilo zdroj pri zvyšných 220 (27 ďalších chýb opravených), takže zdroj má overený každá ponechaná otázka. Otázok s krátkym kontextom je len 1 %, model ten tvar sám skoro nevolí.
5. ✅ Zadržanie otázok nad 30 slov z App Store verzie, **zapísané v produkcii 2026-12-13**: 1 090 otázok (en 538, sk 283, cs 240, uk 29) → `pending_review` so záznamom `overlong_hold`, 180 prekladov (sk 95, cs 85) → `pending` s `verification.overlong_hold`.
5b. **Nástroj na skrátenie existujúcich otázok** (`apps/quiz-pack-api/scripts/shorten_questions.py`, jadro `app/corpus/shorten*.py`, zadania `prompts/question_shorten.md` a `question_shorten_verify.md`). Pracovný zoznam (JSON) drží stav každého textu, každý krok sa dá zopakovať a pokračovať:
   - `plan` (len čítanie): otázky en/sk/cs/uk a uložené preklady sk/cs, ktoré porušujú pravidlo; len pre dospelých, bez balíkov; zadržané prvé, potom najdlhšie.
   - `rewrite` (predplatné, `session:opus`): skrátenie s rovnakým faktom, odpoveďou a jazykom, zaujímavosť do vysvetlenia; alebo `cannot_shorten` s dôvodom (ostáva zadržané pre človeka). Potom deterministické kontroly (pravidlo, odpoveď nezmenená a nie v otázke, písmo/jazyk, žiadne nové číslo ani meno) a nezávislá kontrola iným zadaním (ten istý fakt, jediná odpoveď, jednoznačné, prirodzené). `--retry-failed` dá zamietnutému textu ešte jeden pokus s dôvodom.
   - `apply` (predvolene náhľad, `--execute`): brány gates-v2 bežia na novom texte (zdroj, jazyková brána sk/cs, kontrola faktov celej otázky; `--factcheck subscription --paid-sample 0.1` = rozhoduje Opus z predplatného, platený model náhodná vzorka v strope 10 USD). Zapíše sa len text, ktorý prešiel: cez `text_edit.write_question_text` a v tej istej transakcii `approved`, záznam `overlong_hold` sa zmaže (vráti sa predchádzajúci). Neprešlý text sa nezapíše: otázka ostáva zadržaná so starým textom (`--release` pre ňu stále funguje). Audit v `provenance.extra.shorten_261`.
   - **Pilot 2026-12-13 bez zápisu** (`docs/testing/runs/shorten-pilot-2026-12-13/`): 70 najdlhších zadržaných (40 en, 20 sk, 10 cs) → 64 skrátených a overených, 2 `cannot_shorten` (možnosti čítané v texte otázky), 4 zamietnuté kontrolami. Medián slov 42 → 13, najdlhšia 22. Spotreba pod 1 % týždenného limitu.
   - Celý plán: 3 616 otázok (en 1 480, sk 991, cs 965, uk 180) + 15 prekladov; 329 prekladov čaká na skrátený anglický originál.
   - **Rozšírenie neskôr (nepostavené): preklady.** Skrátenie anglického textu zastará jeho schválené preklady sk/cs (trigger), App Store ich potom prekladá za behu. Ďalší krok v tom istom behu: preložiť nový anglický text, zapísať ako `pending` a pustiť bránu prekladov (`translation_runner.verify_rows`), čím sa vybavia aj položky `after_parent`. Miesto napojenia: `shorten_apply.apply_questions` po zápise schválenej otázky. Väčšina anglických otázok (~1 400 z ~1 680) uložený preklad nemá.
6. Merať: dĺžka otázok pred a po, podiel zamietnutých kontrolou, hodnotenia otázok od hráčov.

## Riziká

- Priama otázka môže byť nejednoznačná alebo príliš ľahká; pravidlo žiada najmenší nutný spresňujúci údaj.
- Prepis mení text schválených otázok: každá musí znova prejsť kontrolou faktov.

## Shortening apply: proven on a real database, search vectors (2026-12-13)

- `tests/corpus/test_shorten_apply_db_261.py` runs apply against the local Postgres (real hold, real gates with canned verdicts, real trigger): pass, failed gate (old text stays held, `--release` works), text edited since plan, re-run no-op, translations, vectors, paid-cap summary.
- Sk/cs translations of a shortened English parent: approved ones go `stale` (trigger) and leave `approved_languages`; held ones stay pending+held. The tool does not re-translate them (`AFTER_PARENT`, later step).
- Search vectors: `embedding` (serve-time retrieval and recent-question diversity) and `embedding_qa` (import dedup) are not touched by the trigger, so apply embeds the new text again (text-embedding-3-small, importer's function, one batch per gate chunk, same transaction as the text; a failed call writes nothing, `embed_failed`, retried). Cost about $0.00000x per text, well under a cent for 3,600 texts; `backfill_embedding_qa.py` only fills NULLs, so it is no substitute for the `embedding` column. `--execute` needs `OPENAI_API_KEY`.
- Paid cap reached: the paid spot check is skipped, the Opus verdict stands, and the apply summary prints `MONTHLY PAID FACT-CHECK CAP REACHED`. `--paid-sample 0.05` is accepted.

## Skrátenie zadržaných otázok v produkcii (2026-12-13/14)

Všetkých 1 090 zadržaných otázok (nad 30 slov) prešlo skrátením a bránami gates-v2, zapísané v produkcii (`--applied-by claude-session-2026-12-13`, `--factcheck subscription --paid-sample 0.05`).

| jazyk | zadržané | späť v App Store | ostáva zadržané: fakty pod 0,90 / fakty zlyhali / jazyková brána / iné | nedá sa skrátiť | prepis neprešiel kontrolou |
|---|---|---|---|---|---|
| en | 538 | 392 | 92 / 33 / – / 1 (zakázaný zdroj) | 5 | 15 |
| sk | 283 | 168 | 36 / 14 / 21 / – | 3 | 41 |
| cs | 240 | 139 | 32 / 16 / 18 / – | 0 | 35 |
| uk | 29 | 19 | 6 / 2 / – / – | 0 | 2 |

- **Schválené texty pre dospelých v App Store verzii** (rovnaké počítanie ako tabuľka zadržania): en 1 706 (pred zadržaním 1 852, po ňom 1 314), sk 1 451 (1 667 / 1 289), cs 1 459 (1 653 / 1 328), uk 290 (300 / 271). Sk a cs majú o 6 a 8 textov menej, než by dalo sčítanie: preklady skrátených anglických otázok zastarali (trigger) a App Store ich prekladá za behu.
- **Kontrola po zápise (len čítanie):** 718 riadkov so záznamom tejto session, všetky `approved` s novým textom, žiadny nad 22 slov; 372 neprešlých ostáva `pending_review` + `overlong_hold` so starým textom; žiadna schválená otázka pre dospelých nad 30 slov. Smoke `api.trubbo.app` OK.
- **Oprava zadania pre sk/cs** (verzia `shorten-2026-12-13c`): skrátený text písať, ako hovorí rodený hovorca (žiadne kalky, české tvary v slovenčine a naopak), otázka gramaticky sedí na pevnú odpoveď, opraviť aj jazyk vysvetlenia; kontrola „natural“ posudzuje aj vysvetlenie a tvar odpovede. `rewrite --redo-verified` prepísal ešte nezapísané a jazykovou bránou zadržané texty. Jazyková brána potom pustila asi 90 % sk/cs textov.
- **Platená kontrola faktov:** mesačný strop 10 USD bol na december vyčerpaný, takže všetkých 22 náhodných platených kontrol sa preskočilo a rozhodol verdikt Opus z predplatného. Spotreba predplatného za záverečnú časť: týždenný limit 33 % → 37 %.
- Niekoľko volaní kontroly faktov (Opus cez `claude -p`) narazilo na limit 8 krokov (`error_max_turns`, chyba v logu); takýto text sa nezapísal (`factcheck_unchecked`) a ďalší beh ho skontroloval znova.
- **Kandidáti na vyradenie** (pôvodný text tiež neprejde kontrolou, nič sa nevrátilo cez `--release`): svadobná torta (vysvetlenie o prvom výročí bez dôkazu, zdroj 403) a chladiace potrubia Hooverovej priehrady (aj originál len 0,85).
- 92 anglických otázok drží len dôvera pod 0,90 (45 z nich presne 0,88) bez konkrétnej chyby; či je latka 0,90 pre skrátené texty primeraná, rozhodne founder.

**Ostáva:** asi 2 500 otázok medzi novým pravidlom a 30 slovami je v App Store stále v dlhom tvare. Ďalší krok: `plan` bez `--held-only`, rovnaký postup (rewrite → retry → apply po 100), v týždenných dávkach podľa limitu predplatného.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#261 — Priame, jednoduché otázky** (founder 2026-12-13) — väčšinou jedna priama veta, asi jedna z piatich s krátkym kontextom, zaujímavosť až vo vysvetlení; pravidlo predvolene zapnuté pre všetky nové otázky; ďalej 500 ukrajinských otázok a prepis existujúcich od najdlhších — [plán](../issues/issue-261-plain-direct-questions.md)
