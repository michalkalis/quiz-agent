# Issue #238 — Brány kvality otázok: celá otázka proti zdroju, jazyk pred schválením, prekontrolovanie fondu

**Triage:** enhancement · in-progress

**Review:** /design-soundness 2026-10-25 — 1. kolo UNSOUND 0,55 (hash pri hraní, sťahovanie zdroja, rozklad na tvrdenia bez prior art) → opravené → 2. kolo SOUND 0,8.

**Stav k 2026-11-18:** nič nepostavené. Founder 2026-11-18: ďalšia úloha PO vydaní verzie 1.3. (Číslo bolo pôvodne 212, zmenené na 238, lebo 212 patrí „Hra spolu (multiplayer)".) Čo už je na `main` (plán to nenavrhuje znova; F1–F6 dopĺňajú len diery pod tým):
- Fact-check s webom (#166 — fact-check provider, `verification/fact_verifier.py`): dnes overuje dvojicu otázka–odpoveď, nie vysvetlenie (diera P1 platí).
- Kontrola prirodzenosti sk/cs (#211 — prirodzené sk/cs otázky, hotové) + preklad-verifikácia (`translation_verification/`) + jazyková oprava zákazkových balíkov (`orchestrator/stages/language_fix.py`, PR #836, #840 zapnutá predvolene).
- Deterministické brány (#163 — brány pred kritika; #177 — strojové schválenie, `gates-v1` v `corpus/importer.py`, `scoring/machine_approval.py`, `scoring/craft_guards.py`) a kontrola zodpovedateľnosti (`verification/answerability.py`).
- Kontrola témy zákazkového balíka pred platbou (#233 — kontrola témy, `topic_check.py`) a vek pri detskom balíku (#236 — rodinná sekcia, `kids_check.py`); #843 — zákazkové balíky nenechajú dve otázky na tom istom fakte.
- Brány vedia po ukrajinsky (#231 — ukrajinčina, PR #824).

**Status:** 2026-12-25: brány bežia, 300 stiahnutých otázok je späť v hre. Ostáva nový preklad 37 prekladov a jazyková oprava 89 slovenských a českých otázok. Predošlé označenie: enhancement · in progress (kroky 1–5 hotové, F6 v PR 2026-12-04) · Staršie: 2026-10-26 founder schválil plán s rozpočtom **do 50 $** na prvú etapu; potom spolu overíme a ďalšie skupiny otázok pôjdu postupne (po súhlase s nákladom; Max kredit vypršal 2026-11-06). Výsledky prekontrolovania najprv ako prehľad, stav otázok sa mení až po founderovom súhlase.

**Created:** 2026-10-25 · Súvisí: #210 (kontrola obsahu pre Instagram našla 18 chýb), #166 (fact-check provider), #211 (kontrola prirodzenosti sk/cs), #177 (strojové schválenie, gates-v1)

**Podklad:** `docs/research/question-qa-root-cause-2026-10-25.md` (vetva `feat/210-reel-redo`) — 18 potvrdených chýb, príčiny s odkazmi do kódu, rozsah v prod.

## Postup

- [x] 1. Regresný set (PR #1082): 18 chýb + 32 `hold` + 2 kontroly falošných poplachov v `tests/fixtures/qa_gates_238/regression_cases.json`; nepostavené brány = strict xfail s krokom plánu.
- [x] 2. F2 + F3 zdroj: `verification/source_fetch.py` (MediaWiki extrakt s `revid`, trafilatura, inak `unavailable` s dôvodom; Playwright nie je závislosť, záloha sa nerobí), `excerpt_check.py`, `source_quality.py` + `source_hosts.json` (verzovaný zoznam). Zatiaľ nezapojené do importu. Regresný set: 4/18 chýb chytené (zdroj), 46 prípadov čaká na kroky 3–5.
  - Vzorka 52 zdrojov: 10 nestiahnuteľných (19 %: 403 ×3, 404 ×2, PDF ×2, JS ×1, spojenie ×1, timeout ×1). Výňatok nájdený len v 17/42 stiahnutých: väčšina `source_excerpt` je parafráza, aj u oboch kontrol → krok 3 nesmie brať nezhodu výňatku ako tvrdý pád bez evalu.
- [x] 3. F1 fact-check celej otázky + latka 0,9 (2026-12-04) — `verification/whole_question_check.py`, prompt `prompts/whole_question_factcheck.md`, eval `scripts/qa_gates_238_eval.py`. Eval v2: 11/12 chýb; 9 z 40 čistých označených (22,5 %), ale nezávislá kontrola agenta: 5 skutočných chýb v otázkach, 2 nejasné, len 2 falošné poplachy spôsobené kontrolou (5 %). Opravy kontroly: nečitateľná odpoveď modelu = jeden opakovaný pokus, potom `unchecked` (zadržať); mŕtvy zdroj + všetky tvrdenia podložené na úrovni latky = prejde s návrhom výmeny zdroja pre foundera. Replay bez platených volaní: 11/12, žiadny riadok sa nezmenil (32b4d4d6 má istotu 0,86 < 0,9). Útrata kroku 4,92 $. **Pred akoukoľvek zmenou stavu ide foundrovi zoznam 5 skutočných + 2 nejasných otázok** (f02be594, 2b8604ff, 617a361d, 3fc75662, c9985c8f; a44a78a1, 992c9068); verdikty urobil agent, founder ich ešte nevidel. Čísla: `docs/testing/runs/qa-gates-238-eval-2026-12-02/README.md`.
- [x] 4. F4 jazyková brána (2026-12-02): `generation/language_gate.py` (model `NATURALNESS` číta otázku, odpoveď, možnosti, vysvetlenie; verdikt `pass | fail | unchecked`, `unchecked` = zadržať) + `generation/text_hygiene.py` (zvyšok za vetou, nedokončená veta, medzery, odpoveď v 7. páde k otázke v inom páde; preklad: čísla, roky, desaťročia, jednotky proti EN). Zatiaľ nezapojené (krok 5). Eval cez predplatné (1 beh, `session:claude-opus-5-5`): jazykové chyby 12/13 (všetkých 7 sk/cs chýb + 6/6 `hold`; 8f0a53b1 „prodává“ nechytené, chytí ho kvalita zdroja); poplachy 4/32 čistých, z toho 2 skutočné chyby (česká otázka po anglicky 3c8fed34, „Ktorému súostroviu?“ → „Havaj“ 405c055e), 2 sporné (8c0d5785, kontrola c90959f3). Zhoda s EN rodičom: 13/2 919 schválených prekladov označených (prevažne čísla slovom). **Odchýlka:** vlastné mená sa deterministicky nekontrolujú (25–68 % poplachov: Earth/Zem, Hungary/Maďarsko). Anglický preklep 7912ba33 nemá bránu (F4 je len sk/cs). d4d813af chytá zhoda pádu; jeho príčina (úprava po schválení) ostáva na krok 5.
- [x] 5. F5 hotové a v produkcii (2026-12-04, PR #1117 — schválenie viazané na presný text; migrácia sa dá spustiť opakovane po neúspešnom doplnení odtlačkov). Po nasadení počty v prode nezmenené: otázky approved 3 079, pending_review 390, archived 1 662, rejected 12; preklady approved 2 919, rejected 201. Odtlačok počíta databáza (`question_approval_fingerprint`, trigger na `questions` aj `question_translations`), takže ho žiadny zápis nemôže nechať zastaraný; zmena textu schválenej otázky = `pending_review` + `approval_revoked` (dôvod, kto, polia, starý odtlačok), preklady EN rodiča `stale`, upravený schválený preklad `pending`. Skripty idú cez `app/corpus/text_edit.py::write_question_text` (zatiaľ jediný skript, ktorý mení text: `check_naturalness.py --apply`). Verzia brány v odtlačku = `reviewed_by` riadku. Synchronizácia s Chromou vypustená: Chroma je vyradená (#229 — audit vyhľadávania a kontroly duplikátov; v kóde žiadny klient). d4d813af teraz chytá aj F5 samostatne. F6 čaká na rozhodnutie foundera o prevádzkovej cene.
- [x] F6 jediná cesta do `approved` cez importér (2026-12-04, PR tohto kroku, ešte nenasadené). `app/corpus/qa_gates.py` + importér: riadok, ktorý prejde pravidlom #177, je len *kandidát*; `approved` (`machine:gates-v2`, vlastný `reviewed_at`) dostane až po kvalite zdroja (zakázaný druh = zadržať, neznámy host prejde), jazykovej bráne sk/cs (`unchecked` = zadržať) a stiahnutí zdroja + fact-checku celej otázky s istotou ≥ 0,9 (mŕtvy zdroj len podľa pravidla z kroku 3, zakázaná náhrada = zadržať). Všetko ostatné `pending_review` s dôvodom v `pending_reasons` a záznam v `generation_metadata.extra.gates_v2`. Fact-check pripnutý na `gpt-5-mini` priamo cez OpenAI (`PinnedFactVerifier`: ani `LLM_ROLE_FACTCHECK`, ani session nič nezmenia). `--review-status approved` ostáva prijatý, ale je to len žiadosť (`extra.approval_request`, kto ju dal), ide cez tie isté brány; ostatné vynútené stavy (karanténa) bez zmeny. Dry run brány nespúšťa, nič neschváli. Mesačný strop: tabuľka `qa_factcheck_spend` (migrácia `a238f6c1d2e3`, len pridáva, `IF NOT EXISTS`), rezervácia odhadu pred volaním pod advisory zámkom, potom skutočná cena; nad stropom sa nevolá, `unchecked` „monthly budget reached“, jedno hlasné hlásenie za beh. Nastavenia `QA_FACTCHECK_MONTHLY_CAP_USD` (10), `QA_FACTCHECK_CALL_ESTIMATE_CENTS` (10). Existujúce riadky sa nekontrolujú ani nemenia. Zákazkové balíky túto cestu nezdieľajú (importér nevolajú). **Admin import uzavretý (2026-12-07):** `POST /questions/import` v `apps/quiz-agent/app/api/admin.py` už `approved` nikdy nenastaví; žiadosť sa uloží ako `pending_review` s `extra.approval_request` a odpoveď ich vypíše v `approval_downgraded_ids`. Ručné `POST /questions/review-status` (`status=approved`) bránami neprechádza (zámerne, ľudské rozhodnutie). Po revízii: poistka stropu účtuje neúspešné/neodmerané volanie na odhad (nie 0), jazyková brána ide po 10 a je pripnutá na `claude-opus-5-5`, neparsovateľná URL zdroja = zakázaný `no_host`, embedding a štítok lokálnosti idú pred platenými bránami, cena brán sa pripočíta do `--max-usd` fresh top-upu. Regresný set: 40 zachytených prípadov prejde celou bránou a ani jeden nie je `approved`; 10 strict xfail ostáva (9 minutí modelu z evalu, 1 anglický preklep bez brány) — žiadny nebol xfail kvôli F6.
- [x] Pravidlo overených tvrdení pre generátor zapnuté predvolene (2026-12-20, PR #1289).
- [x] Oprava vysvetlenia namiesto stiahnutia otázky (2026-12-20): `corpus/explanation_repair.py`, zapína ju len importér (`EXPLANATION_REPAIR`, predvolene zapnuté); nález len vo vysvetlení → sporné tvrdenia preč (Opus, len uberať) → jazyková brána a kontrola faktov znova → schválené len keď prejdú, inak zadržané s pôvodným textom; záznam v `gates_v2.explanation_repair`. Skúška na 15 stiahnutých otázkach: 7 zachránených (`docs/testing/runs/explanation-repair-238-2026-12-20/`). Ďalej: tá istá oprava pre 746 už stiahnutých otázok (treba cestu, ktorá zmenený text aj uloží; skripty na opakovanú kontrolu ho dnes neukladajú, preto majú opravu vypnutú).
- [x] Oprava už stiahnutých otázok (2026-12-22, PR #1304, founder: z predplatného): z 527 s nálezom len vo vysvetlení je 300 opravených a späť v hre (en 117, sk 74, cs 109), 227 ostáva stiahnutých bez zmeny; 219 s chybou v otázke alebo odpovedi sa neopravovalo. Záznam: `docs/testing/runs/repair-pulled-238-2026-12-22/`. Ostáva: nový preklad 37 sk/cs prekladov opravených anglických otázok; 89 sk/cs otázok zastavila jazyková brána (chyba v otázke, treba jazykovú opravu).
- [ ] 6–10 deploy, prekontrolovanie, opravy

## Cieľ a definícia hotového

Schválená otázka (`review_status = approved`, ktorú hrá appka) nemá chybu vo faktoch ani v jazyku v žiadnom poli, ktoré hráč vidí alebo počuje.

Hotové, keď:
1. Všetkých 18 chýb z podkladu nová sada brán (`gates-v2`) zachytí — regresný set v testoch, každá chyba = jeden prípad, ktorý musí padnúť.
2. Žiadna cesta do `approved` neobíde `gates-v2` (import, ručné hodnotenie, vynútený `--review-status`, úprava textu po schválení).
3. Celý schválený fond (1 519 korpus + 644 sk/cs preklady) prešiel `gates-v2`; čo neprešlo, je v `pending_review` s dôvodom, nič nezmazané.
4. Kvalita otázok sa neznížila: prísnejšia latka len vyraďuje, nemení obsah prešlých otázok.

## Príčiny → oprava (zhrnutie podkladu)

| # | Príčina (počet chýb) | Štrukturálna oprava |
|---|---|---|
| P1 | Fact-check vidí len otázku + odpoveď, nikdy vysvetlenie (9) | F1 celá otázka proti zdroju |
| P2 | Jazyková kontrola sk/cs číta len otázku a o schválení nerozhoduje (7) | F4 jazyková brána všetkých polí pred schválením |
| P3 | „ok“ s nízkou istotou prejde; akákoľvek URL je zdroj (4) | F2 zdroj sťahujeme sami + F3 latka a kvalita zdroja |
| P4 | Staré importy bez brány (3) | F6 jediná cesta do approved + prekontrolovanie |
| P5 | Úprava po schválení nič nespustí (1, systémová diera) | F5 schválenie viazané na presný text |

## Štrukturálne opravy

### F1 — Fact-check celej otázky
- Overovač dostane všetko, čo hráč vidí a počuje: otázka, možnosti (MCQ), správna odpoveď, vysvetlenie (to sa číta nahlas).
- Prompt sa mení z „over pár otázka–odpoveď“ na „rozlož na tvrdenia a každé over“ — overený vzor rozkladu na atomické tvrdenia: FActScore (Min et al., EMNLP 2023), SAFE (Wei et al., Google DeepMind 2024), FacTool (Chern et al. 2023). Build-vs-adopt: preberáme vzor (prompt), nie knižnicu — tie sú postavené na dlhé texty a vlastné vyhľadávanie, naša otázka má 3–6 tvrdení a už máme overovač s webom.
- Výstup: tvrdenia so stavom `supported | unsupported | contradicted` + citácia.
- Pravidlo podľa druhu tvrdenia (rieši hlavný zdroj falošných poplachov z FActScore/SAFE — tvrdenia, ktoré zdroj nespomína):
  - **Kontrolovateľné fakty** (čísla, mená, názvy diel, dátumy, miesta, príčiny, superlatívy, tvrdenie v otázke): musia byť `supported` zdrojom alebo dôveryhodným webom; `unsupported` aj `contradicted` = nález (Star Wars, Styles, slon, krokodíl, Maine).
  - **Rámcovanie a kolorit** („je to obľúbená tradícia“): nález len pri `contradicted`.
- Ak je odpoveď správna, ale tvrdenie v otázke nepravdivé → nález (prípad Star Wars).
- Kontrola súdržnosti riadku: vysvetlenie nesmie protirečiť vlastnému `source_excerpt` (slon 40 000 vs 150 000).

### F2 — Zdroj si sťahujeme sami
- Build-vs-adopt (preberáme, nestaviame):
  - **Wikipédia** (väčšina zdrojov): MediaWiki API (`action=query&prop=extracts`, `explaintext`, s `revid`) — čistý text bez HTML, pripnutá revízia. Nahrádza aj ručné delenie na vety podľa „. “ (`wikipedia_source.py:140`, rozbilo názov albumu Harryho Stylesa).
  - **Ostatné stránky:** `trafilatura` (open-source extraktor hlavného textu, štandard v NLP pipeline); keď vráti prázdno (JS stránka), záložne predinštalovaný Playwright/Chromium.
- Uloží sa stiahnutý text, `revid`/dátum a hash stránky → opakované behy (dry run vs zápis) sú porovnateľné aj keď sa Wikipédia medzitým zmení.
- Deterministicky sa overí, že `source_excerpt` je v texte (po normalizácii medzier, úvodzoviek, pomlčiek; tolerancia na drobné úpravy cez fuzzy zhodu, hranicu nastaví eval); nezhoda = nález „výňatok nie je zo zdroja“.
- Overovač dostane stiahnutý text ako hlavný dôkaz; webové vyhľadávanie len ako doplnok (zdroj v inom jazyku — Hromnice, alebo tvrdenie mimo stránky).
- **Nedostupný zdroj** (bot-blok, cookie wall, paywall, 404) nie je automaticky pád: overovač skúsi web; ak nájde dôveryhodný zdroj, ktorý tvrdenia nesie, navrhne ho ako nový `source_url` — ten musí prejsť celé F2 + F3 a je označený na kontrolu foundera (model si nesmie schváliť vlastný dôkaz). Ak nie → `pending_review` s dôvodom „chýba overiteľný zdroj“. Dry run (krok 7) ukáže podiel nedostupných ešte pred akýmkoľvek zápisom.

### F3 — Latka istoty a kvalita zdroja
- Schválenie len pri „ok“ s vysokou istotou. Východisko: skóre ≥ 0,9 (stredná 0,7 a nízka 0,5 → `pending_review`); konečnú hranicu nastaví eval (presnosť/záchyt pri každej hranici), nie pevné číslo — istota je vlastný odhad modelu bez kalibrácie.
- Kvalita zdroja: zoznam zakázaných typov (fóra, diskusie, produktové stránky a e‑shopy, `dev`/`staging`/`localhost` hosty, listicle/clickbait) + preferované (Wikipédia, encyklopédie, inštitúcie, úrady, odborné a seriózne spravodajské zdroje — podľa `feedback_source_trust_hierarchy`). Neznámy host ide na klasifikáciu modelom; výsledok sa ukladá s verziou do prehľadného zoznamu v repe (dá sa skontrolovať a opraviť, zlý verdikt neplatí ticho pre všetky otázky).
- Pravidlo „každá otázka musí mať zdroj“ ostáva; nové je, že zdroj musí byť dôveryhodný a musí tvrdenia skutočne niesť.

### F4 — Jazyková brána sk/cs pred schválením
- Kontrola prirodzenosti/gramatiky (#211, model `NATURALNESS` = Opus 5.5, bez zmeny) číta otázku, odpoveď, možnosti aj vysvetlenie.
- Jej verdikt je súčasť schvaľovacieho pravidla (`machine_approval.py`); v importéri beží **pred** rozhodnutím o schválení, nie po ňom.
- Deterministická hygiena textu: odtrhnuté zvyšky na konci vety (P+R „ďalej MHD“), zhoda pádu odpovede s otázkou („Aké budú?“ → odpoveď v 1. páde), zdvojené medzery, nedokončené vety.
- Preklady sk/cs anglických otázok prechádzajú rovnakou jazykovou bránou; fakty sa overujú na EN rodičovi; navyše deterministická kontrola, že čísla, roky, jednotky a vlastné mená v preklade sedia s EN rodičom (preklad môže priniesť vlastnú chybu).

### F5 — Schválenie viazané na presný text
- Pri schválení sa uloží odtlačok (hash) presného textu viditeľných polí (otázka, možnosti, odpoveď, vysvetlenie — tak, ako ich hráč dostane; pre sk/cs preklad jeho vlastné polia) + verzia brán.
- **Vynútenie na strane zápisu, nie pri hraní:** všetky zmeny textu idú cez jednu funkciu v repozitári otázok, ktorá prepočíta odtlačok a pri zmene zhodí otázku do `pending_review`; poistka v databáze (trigger na textových stĺpcoch), aby to neobišiel ani priamy SQL zápis. Ak sa zmení EN rodič, jeho preklady idú tiež do `pending_review`.
- Každá zmena stavu/textu sa premietne aj do kópie vo vyhľadávači otázok (Chroma) v tej istej operácii; inak by sa stiahnutá otázka hrala ďalej.
- Appka a jej vyhľadávanie otázok ostávajú bez zmeny (filtrujú len `approved`) — žiadna práca navyše pri hraní, žiadna zmena API.
- `check_naturalness.py --apply`, autofix a štýl domu prechádzajú touto funkciou.

### F6 — Jediná cesta do `approved` (cez importér; admin import je známa otvorená výnimka)
- `GATE_VERSION = machine:gates-v2`.
- Zrušiť vynútený `--review-status approved` v importéri (alebo ho podmieniť prejdením brán).
- Founderovo hodnotenie zábavnosti sa ukladá zvlášť; samo nenastaví `approved` bez brán.
- Model fact-checku pripnutý: v session behu sa už ticho nemení na `session:sonnet`. Zmena modelu len s eval dátami a súhlasom foundera.
- Audit: `reviewed_at` po riadkoch, nie jeden čas za celý import.

## Model a náklady

**Modely (bez zmeny bez súhlasu):** fact-check ostáva na schválenom `gpt-5-mini` + web (#166, 7/7 na referenčnom sete); jazyková brána ostáva na Opus 5.5. Nový je len rozsah (celá otázka) a stiahnutý zdroj.

**Podmienka pred prekontrolovaním:** eval nových brán na sete 18 chýb + ~40 čistých schválených otázok (kontrola falošných poplachov). Ak `gpt-5-mini` s novým promptom nezachytí aspoň 17/18 faktických+zdrojových chýb, prinesiem founderovi porovnanie s Opus 5.5 / Sonnet 5 a rozhodnutie o modeli — nie tichú výmenu.

**Odhad nákladov (prekontrolovanie celého fondu):**

| Krok | Počet | Cena / ks (odhad) | Spolu |
|---|---|---|---|
| Fact-check celej otázky (gpt-5-mini + stiahnutý text; web len ako doplnok) | 1 519 korpus (preklady dedia EN výsledok) | 3–8 ¢ (horná hranica = web pri každej) | 45–120 $ |
| Jazyková brána sk/cs, všetky polia (Opus 5.5, dávky po ~10) | 823 natívnych + 644 prekladov = 1 467 | 1–2 ¢ | 15–30 $ |
| Klasifikácia neznámych hostov zdroja | ~300 hostov | <1 ¢ | <3 $ |
| Eval (18 chýb + 40 čistých, 2–3 kolá) | ~170 behov | 5–10 ¢ | ~15 $ |
| Rezerva na opakovanie po oprave promptu | — | — | ~30 $ |
| **Spolu** | | | **~110–200 $** |

Stiahnutie zdrojových stránok je zadarmo (priame HTTP). Prevádzka nových otázok: +1–3 ¢ na otázku oproti dnešku. Čísla sa spresnia po evale; ak by prekročili 250 $, zastavím a pýtam sa.

## Rozpočet po etapách (founder 2026-10-26)

- **Etapa 1 (strop 50 $):** brány F1–F6 v kóde, eval (~15 $), skúšobné prebehnutie bez zápisu na 145 starých EN (~8 $), 96 prepísaných (~6 $) a 316 s nízkou istotou (~20 $). Ak by sa strop blížil, poradie je 145 → 96 → 316 a zastavím pred prekročením.
- **Ďalšie etapy:** zvyšok fondu a preklady po skupinách, každá s vlastným súhlasom foundera a odhadom.

## Čo sa stane s otázkou, ktorá neprejde

- Presun `approved → pending_review`, **nikdy zmazanie**. Do metadát sa uloží dôvod (zoznam nálezov, verzia brán, dátum), takže sa dá vrátiť.
- Ak neprejde EN rodič, idú do `pending_review` aj jeho sk/cs preklady.
- Appka ju hneď prestane hrať (hrá len `approved`).
- Fronta opráv:
  1. Automatická oprava len tam, kde je to bezpečné: jazykové chyby (prepis s rovnakým obsahom) a vysvetlenie prepísané výlučne zo stiahnutého zdroja → znova celé `gates-v2` → späť do `approved`.
  2. Faktická chyba v otázke/odpovedi alebo slabý zdroj bez náhrady → ostáva v `pending_review` (nová otázka sa negeneruje automaticky).
- Pred hromadnou zmenou stavu report: koľko padne podľa jazyka/kategórie. Ak by niektorý jazyk alebo kategória klesla pod úroveň, ktorá ovplyvní hranie (napr. opakovanie otázok), ukážem to founderovi pred zápisom.

## Poradie krokov

Každý krok = vlastné PR podľa `.claude/rules/shared.md`. Nič v prod pred súhlasom foundera s týmto plánom.

1. **Regresný set** — 18 chýb z podkladu + 30 záznamov `hold` z druhého kola ručnej kontroly #210 (`apps/social-studio/batches/content-review.json` na `feat/210-reel-redo`), 2 vyradené z podkladu ako kontrola falošných poplachov ako testovacie dáta; testy, ktoré dnes prejdú a majú padnúť.
2. **F2 sťahovanie zdroja + overenie výňatku + kvalita zdroja (F3 časť zdroj)** — deterministické, lacné, bez modelu.
3. **F1 fact-check celej otázky + latka 0,9 (F3)** — nový prompt, eval na regresnom sete + 40 čistých. Brána: ≥ 17/18, falošné poplachy ≤ 10 %.
4. **F4 jazyková brána všetkých polí pred schválením + hygiena textu.**
5. **F5 odtlačok textu (zápis + DB trigger) + F6 jediná cesta do approved, `gates-v2`** — appka a API bez zmeny.
6. **Deploy quiz-pack-api** (brány pre nové otázky) — po kroku 5.
7. **Prekontrolovanie, len čítanie (dry run)** v poradí rizika: 145 starých EN bez brány → 316 s nízkou istotou → 96 prepísaných po schválení (+9 stále označených) → zvyšok korpusu → 644 prekladov. Výsledok: report počtov a nálezov, žiadny zápis.
8. **Prehľad founderovi, po súhlase zápis stavov** po skupinách v rovnakom poradí: `approved → pending_review` s dôvodom; po každej skupine kontrola, že množina otázok, ktoré vyhľadávač vracia, sedí s `approved` v databáze.
9. **Fronta opráv** — bezpečné automatické opravy, znova brány, späť do approved; zvyšok report founderovi.
10. Uzavretie: TODO, INDEX, pamäť.

## Riziká

- **Falošné poplachy** vyradia dobré otázky → eval s čistými otázkami, report pred zápisom, nič sa nemaže.
- **Zdroje sa menia/miznú** (Wikipédia sa upraví) → pri overení sa uloží stiahnutý výňatok a dátum; nedostupný zdroj = hľadať náhradu, nie automatický pád celého fondu (dry run ukáže koľko).
- **Úbytok otázok v sk/cs** → report podľa jazyka pred zápisom (krok 7).
- **Cena** nad odhad → strop 250 $, potom stop.

## Rozhodnutia foundera

- **2026-12-20:** pravidlo overených tvrdení (`GEN_CHECKED_CLAIMS`: vo vysvetlení len to, čím si je generátor rovnako istý ako odpoveďou) zapnuté pre všetky nové otázky vo všetkých jazykoch; vypínač `GEN_CHECKED_CLAIMS=0`. Podklad: porovnanie na 50 témach, 13 z 99 stiahnutých po starom, 6 z 99 s pravidlom (`docs/testing/runs/checked-claims-238-2026-12-18/`). Účinok sa sleduje na bežných dávkach. Founder upozornil: kvalitu otázok z iného pohľadu rieši aj iná session, zmeny v generátore zlaďovať.
- **2026-12-20:** chyba len vo vysvetlení už nemá stiahnuť celú otázku: spornú vetu vyhodiť alebo prepísať a skontrolovať znova; chyba v otázke alebo odpovedi stiahne otázku ako doteraz. Týka sa aj budúcej opravy 746 stiahnutých otázok.
- 2026-12-04: F6 + brány pre nové otázky áno, ale len s mesačným stropom: „OpenAI ostáva, pracujme s tým, čo funguje. Mesačný limit 10 USD. Hráči zatiaľ nie sú, veľa nových otázok netreba.“ Platí len pre nové otázky; existujúci fond sa neprekontroluje (dry run 557 otázok ostáva neschválený).
- 2026-12-03: fact-check runs on OpenAI; founder caps further spend at 2 USD (replaces the 50 USD stage-1 budget); the dry run on 557 questions (17–24 USD) is therefore NOT approved.
- 2026-11-18: Max API kredit (do 11-06) vypršal: etapa 1 (~50 $) je skutočná útrata, pred behom treba founderov súhlas (útrata nad ~3–4 $ sa schvaľuje vopred). Zaradené po vydaní 1.3.
- 2026-10-26: plán schválený, celý odhad (110–200 $) „mega náklad“ → etapa 1 do 50 $, ďalej postupne.
- 2026-10-26: neprešlé otázky najprv ako prehľad, zápis až po súhlase.
- **2026-12-05:** sedem otázok s nálezom: päť opravených podľa návrhu a znova schválených cez gates-v2; otázka o motokrose vyradená (founder: „moc špecifická otázka a nejasná odpoveď“); otázka o borovičke ostáva zadržaná (odpoveď opravená na „Borievky“, vysvetlenie „oveľa silnejšia“ kontrola faktov číta ako silu alkoholu, treba jasnejšiu vetu). Záznam: `docs/testing/runs/dedup-pairs-229-2026-12-04/applied-2026-12-05.json`.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [ ] **#238 — Brány kvality otázok** (schválené 2026-10-26; founder 2026-11-18: ďalšia úloha PO vydaní 1.3, etapa 1 do 50 $ so súhlasom) — fakty celej otázky proti zdroju, jazyk sk/cs pred schválením, prekontrolovanie schváleného fondu — **F1–F5 hotové (F5 v prode 2026-12-04, PR #1117 — schválenie viazané na presný text); F6 čaká na rozhodnutie foundera o prevádzkovej cene** · 2026-12-20: pravidlo overených tvrdení zapnuté pre nové otázky, kontrola pri chybe len vo vysvetlení vetu opraví a overí znova; 2026-12-22: zo 746 stiahnutých otázok 300 opravených a späť v hre, ostáva nový preklad 37 prekladov a jazyková oprava 89 sk/cs otázok — [plan](../issues/issue-238-question-qa-gates.md)
