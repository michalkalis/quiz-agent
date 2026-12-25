# #255 — Hráči môžu nahlásiť problém s otázkou

**Triage:** enhancement · done
**Status:** 2026-12-25: nahlasovanie otázky je v App Store od 1.4. Predošlé označenie: enhancement · in-progress (server a appka zlúčené: PR #1097, #1099, #1147; ďalej stránka „Hlásenia“, stiahnutie po 3 hráčoch, hostia v hre spolu) · Staršie: 2026-12-02: plán podľa rozhodnutí foundera, otázky zodpovedané v ten istý deň (8 dôvodov schválených, stiahnutie po 3 hláseniach, pevné sady sa nemenia, čas v rýchlej hre stojí). 255.1 (server) zlúčený v PR #1079 (server hlásení): tabuľka `question_reports`, `POST /api/v1/sessions/{id}/questions/{question_id}/report`, limity, `question_reported`; nenasadené. Hlásenie poslané po skončení kvízu (offline fronta) sa overí podľa uloženého záznamu kvízu a uloží s `late`. Hosť hry spolu hlási cez `POST /api/v1/rooms/{room_id}/questions/{question_id}/report` (rovnaké telo, odpoveď a limity; len člen miestnosti, otázka musí v hre padnúť; appka ju volá od PR „hlásenie v hre spolu“ (menu „…“ pre hostiteľa aj hostí, bez pauzy hry; čaká na náhľad foundera); hlásenie hosťa po skončení hry server neprijme). 255.2 (appka) postavená na vetve `feat/255-question-report-app`; founder náhľad schválil 2026-12-03 s dvoma zmenami: položka v menu sa volá „Nahlás otázku“ (aj nadpis hárku) a odoslať sa dá aj bez dôvodu (prázdny zoznam dôvodov = len označená otázka; server to prijme po PR #1097). Hosť hry spolu menu „…“ nemal; riešené vo vetve `feat/255-room-report-app`. 255.3 (stránka „Hlásenia“, /web/reports) zlúčená 2026-12-07 v PR #1154 po schválení foundera (karta ukazuje správnu odpoveď, zdroj a id otázky; odkaz na kontrolu otázky zrušený, lebo ten nevie otvoriť živé otázky); 255.4 (stiahnutie po 3 rôznych hráčoch) zlúčené a nasadené 2026-12-09 po schválení foundera (PR #1168 server, PR #1169 časť „Stiahnuté, čaká na tvoje rozhodnutie“ s Vrátiť / Vyradiť na stránke „Hlásenia“): tabuľka `question_pulls`, `exclude_pulled` len v losovaní, issue v trubbo-triage (workflow `question-pulled.yml`, štítok `question-pulled`) + mail; vrátenú otázku stiahnu znova až traja hráči, ktorí ju pred vrátením nehlásili (founder 2026-12-09). 255.5 (bod za neuznanú odpoveď): founder 2026-12-09 rozhodol: tlačidlo v poďakovaní po odoslaní hlásenia, bez limitu, značka „Uznané tebou“ na výsledku otázky (v záverečnom prehľade bez značky), bod sa počíta všade ako správna odpoveď. Zlúčené 2026-12-09: server (PR #1181 bod za neuznanú odpoveď, nasadený; `POST …/questions/{question_id}/accept-answer`, tabuľka `answer_acceptances`), stránka „Hlásenia“ s poznámkou „Hráč si pripísal bod“ (PR #1184, nasadená), appka (PR #1182; príde s ďalším buildom). Tým sú všetky kroky 255.1–255.5 hotové. Neoverené naživo: skutočné stiahnutie otázky v produkcii (zatiaľ žiadna nemá tri hlásenia), hlásenie v hre spolu na skutočnom zariadení, Release build appky; scenár RS-56 (bod za neuznanú odpoveď) nemá vlastný UI test, len jednotkové. Hlásenie hosťa po skončení hry spolu sa ticho zahodí.
**Zdroj:** founder 2026-12-02 (session s rozhodnutiami k hláseniu otázok).
**Nadväzuje:** #155 (hodnotenie otázky v appke pre testerov), #109 (hlasová spätná väzba v bete), #209 (App Store verzia bez testerských prvkov), #238 (brány kvality otázok), #235 (testy mimo bezproblémového priebehu).

## Cieľ

Hráč v App Store verzii nahlási zlú otázku dvoma ťuknutiami, aj keď šoféruje. Founder vidí hlásenia na jednom mieste, zoradené podľa toho, koľko rôznych hráčov nahlásilo tú istú otázku, a zlú otázku stiahne z hry.

**Hotovo** = položka v menu „…“ na obrazovke otázky aj výsledku vo všetkých buildoch; hlásenie sa uloží s otázkou, kvízom, jazykom, buildom a odpoveďou hráča; prehľad pre foundera s počtami; testy pomalej siete, výpadku a chyby servera; udalosť analytiky.

## Rozhodnutia foundera (2026-12-02)

- **Kde:** len v menu „…“ hore na obrazovke otázky (to isté menu je aj na výsledku). Žiadne nové tlačidlá na otázke ani výsledku. Dôvod: v rýchlej hre sa odpoveď hneď neukáže, hlásenie musí ísť priamo z otázky.
- **Čo:** dôvody na ťuknutie + nepovinný text, napísaný alebo nadiktovaný. Od 2026-12-03 nie je dôvod povinný: hlásenie bez dôvodu je obyčajné označenie otázky. Dôvody zo skutočných problémov, ktoré founder hodnotil a hlásil („pokojne aj viac“), vrátane problému so zdrojom.
- **Po odoslaní:** krátke poďakovanie ako animácia, ktorá sama zmizne (nie obrazovka na zatvorenie).
- **Bod za neuznanú odpoveď** „dáva zmysel“: samostatný druhý krok, vlastný náhľad a jeho súhlas, len hra sám (255.5).

## Rozhodnutia foundera k plánu (2026-12-02, druhé kolo)

- **Dôvody:** všetkých osem schválených, ako sú navrhnuté.
- **3 rôzni hráči nahlásia tú istú otázku:** otázka sa stiahne z hry a founder dostane správu. Hlavne musí ostať trvalý záznam, ku ktorému sa dá vrátiť, aj keď mail zapadne; mail je len druhý signál.
- **Pravidlo: stiahnutie nemení sadu, ktorá je už pevná.** Denná výzva si na ten deň nechá svoje otázky, kvíz zdieľaný s kamarátom mu dá tie isté otázky a rozohraná hra si nechá svoje. Stiahnutie platí len pri losovaní nových sád a nových otázok.
- **Rýchla hra:** čas stojí, kým je hárok hlásenia otvorený (hárok zakryje otázku).

## Dôvody (zo skutočných hodnotení a hlásení)

Zdroje: hodnotiace kolá v `docs/testing/runs/` (~420 poznámok foundera: `153-baseline-2026-08-07`, `153-phase-a`, `prompt-ab-2026-10-14`, `*-2026-10-14/ratings_raw`), overenie faktov foundrom `d21b-round-2026-08-18/factcheck_founder_verdicts_2026-08-2{5,6}.json`, rozbor 18 chýb v schválených otázkach `docs/research/question-qa-root-cause-2026-10-25.md`, kalibrácia `docs/research/question-quality-founder-calibration-2026-07-09.md`, TF hlásenia #126 (správna odpoveď vyhodnotená ako zlá), #179 (TF test 2026-09-14), #171 (TF test 2026-09-05).

| Kód | sk | cs | en | Dôkazy |
|---|---|---|---|---|
| `wrong_fact` | Odpoveď alebo fakt nesedí | Odpověď nebo fakt nesedí | The answer or a fact is wrong | 11 chýb potvrdených foundrom (08-25/26: Chavannes nebol Američan, rok Oscara, „Last Christmas“ zastarané); 9 z 18 chýb 10-25 sú nepravdy vo vysvetlení (slon 40 000 vs. 150 000 v zdroji, Yale, Maine) |
| `source` | Problém so zdrojom | Problém se zdrojem | Problem with the source | 13 poznámok foundera („chýba zdroj?“ 4×, YouTube 2×, „X facts“ weby, „pochybný zdroj“); 10-25: zdroj o inej téme (pyramídy), fórum, produktová stránka, vývojová adresa (4 chyby) |
| `answer_rejected` | Moju odpoveď to neuznalo | Moji odpověď to neuznalo | My answer should have counted | #126: „Pravda.“ a „Diamant.“ vyhodnotené ako zlé, opakovane v TF; 3 poznámky „snáď sa uznajú aj iné tvary“ (viking king, opis, hotels); chýbajúca tolerancia pri čísle (E2); #204 (spoľahlivejšie rozpoznanie hlasovej odpovede) |
| `unclear` | Otázka je nejasná | Otázka je nejasná | The question is unclear | ~20 poznámok „zle položená“, „ťažko pochopiteľné znenie“, „divne položená“; nejednoznačná premisa (08-26) |
| `many_answers` | Viac odpovedí je správnych | Víc odpovědí je správně | More than one answer fits | ~8: „viac odpovedí môže byť pravdivých“ 2×, „v šuflíku mám aj notebook“, otázka „buď, alebo“ so 4 možnosťami, Wikipedia 16/17/20 nominácií |
| `gives_away` | Otázka prezrádza odpoveď | Otázka prozrazuje odpověď | The question gives the answer away | 12 poznámok („na aký nápoj“, „natrel tým, čo si ráno dávate na chlieb“, „odpoveď je jasná z textu“); kalibrácia: Jaws, Napoleon; TF #179 Sacher/Demel |
| `language` | Chyba v jazyku alebo preklade | Chyba v jazyce nebo překladu | Language or translation mistake | 7 z 18 chýb 10-25 („drevená rapkáč“, „Oprava fúzov“, „maso nezkazí“); #171 zdvojené slovo v slovenskom preklade; 105 nahlásených znení sk/cs |
| `repeated` | Táto otázka už bola | Tahle otázka už byla | I've had this question before | 5 poznámok „už bola, len inak formulovaná“; 10-22: 187 podozrivých párov, 59 živých duplicít archivovaných |

Vynechané, lebo ich posúdi len founder: „nudná / nezaujímavá“ (~30 poznámok), primeranosť náročnosti, výber tém, formát výber z možností (MCQ) vs. otvorená, dĺžka vysvetlenia. Hráč ich môže napísať do textu. Ukrajinské texty dodá 255.2 s ostatnými reťazcami.

Ďalšie texty: menu „Nahlás problém s otázkou“ / „Nahlas problém s otázkou“ / "Report a problem"; pole „Napíš alebo povedz, čo nesedí (nepovinné)“ / „Napiš nebo řekni, co nesedí (nepovinné)“ / "Type or say what's wrong (optional)"; tlačidlo „Pošli“ / „Pošli“ / "Send"; poďakovanie „Vďaka, pozrieme sa na to.“ / „Díky, podíváme se na to.“ / "Thanks, we'll take a look." Pred zlúčením prejdú `copy-review`.

## Smer

- **Vlastný záznam hlásenia, nie existujúca spätná väzba.** `POST /feedback` ide do triage repa ako voľný text bez väzby na otázku; počty na otázku by sa nedali spočítať. `/sessions/{id}/flag` len zapíše riadok do logu a nič ho nečíta. Nový endpoint v quiz-agent `POST /sessions/{id}/questions/{question_id}/report` overí, že otázka v tom kvíze naozaj padla, a zapíše do novej tabuľky `question_reports` v spoločnom Postgrese: otázka, kvíz, účet, jazyk, build a kanál (TF / App Store), obrazovka (otázka / výsledok), druh hry (sám, spolu, s deťmi, denná výzva, balík), kódy dôvodov, text do 500 znakov. **Odpoveď a verdikt hráča berie server z vlastného záznamu kvízu**, appke neverí. `/flag` ostáva kvôli starým buildom, mŕtvy `flagQuestion` v appke zmizne.
- **Founder číta na jednom mieste:** nová stránka „Hlásenia“ vo webe quiz-pack-api vedľa `/web/review` a `/web/stats`. Otázky zoradené podľa počtu rôznych hráčov, rozpis dôvodov, texty, odpovede hráčov, odkaz na kontrolu otázky (tam už je „zamietnuť / na prepracovanie“). Hlásenia testerov sú označené a dajú sa odfiltrovať.
- **Spam a zneužitie:** jeden účet = jedno hlásenie na otázku (nové prepíše staré), najviac 20 hlásení za deň a 10 za minútu na účet, text do 500 znakov. Počty na stránke rátajú rôzne účty, nie hlásenia.
- **Slabá sieť:** hárok sa po „Pošli“ hneď zavrie, hlásenie ide na pozadí. Úspech = poďakovanie. Bez siete alebo pri chybe sa hlásenie uloží v telefóne (najviac 20), odošle sa pri ďalšom otvorení appky a hráč uvidí krátku správu „Hlásenie pošlem, keď budeš online.“ Nič nečaká, nič sa nestratí potichu. Testy podľa pravidla #235: pomalá odpoveď, výpadok, timeout, chyba servera, poškodená odpoveď.
- **Analytika:** serverová udalosť `question_reported` (kódy dôvodov, obrazovka, druh hry, `has_text`, `answered`; nikdy text) a v appke `question_report_opened` (obrazovka), aby bolo vidno otvorené vs. odoslané. Zápis do `taxonomy.py` a `docs/product/analytics-events.md`. Overiť, či súkromnostný štítok App Store už pokrýva text od hráča (ponúka ho aj „Send feedback“ v Nastaveniach).
- **Hlasom, bez písania:** stačí ťuknúť dôvod a „Pošli“; text sa dá nadiktovať tým istým diktovaním ako v hodnotení (#155). Nový hlasový povel nie (štyri povely ostávajú).
- **Hra spolu a S deťmi:** hlási ten, kto drží telefón s menu; na diaľku každý hráč zo svojho telefónu (či hosť menu „…“ má, overí 255.2 v kóde). V hre spolu hlásenie nikdy nezastaví ani nezmení hru ostatným (pauza patrí len hostiteľovi). V režime „S deťmi“ ovláda rodič, žiadne špeciálne UI; druh hry sa uloží, aby hlásenia na detské otázky boli vidno.
- **Stiahnutie z hry (255.4):** pri 3. rôznom účte sa zapíše riadok do novej tabuľky `question_pulls` (otázka, kedy, počty dôvodov, stav `pulled` / `returned` / `retired`). Nie je to zmena `review_status`, tú by čítali aj pevné sady. Vynechanie zapína výslovný parameter `exclude_pulled=True` v `_build_metadata_filters` (predvolene vypnutý), ktorý odovzdávajú len cesty, ktoré losujú: `get_next_question` (aj jeho záložné hľadanie), `count_available` (aby počet sedel s tým, čo sa vylosuje), `daily_candidates` a `_band_filters` (pool nových kôl S deťmi). `shared_question()` volá `_build_metadata_filters("random", session)` tiež, ale parameter neodovzdá, takže pre zdieľaný kvíz sa nič nemení. Na stránke „Hlásenia“ je hore zoznam „Stiahnuté, čaká na tvoje rozhodnutie“ s akciami **Vrátiť** (stav `returned`, otázka sa znova losuje) a **Vyradiť** (existujúce zamietnutie v kontrole otázky; to sa už riadi dnešnými pravidlami, zdieľaný kvíz zamietnutú otázku vynechá).
- **Trvalý záznam viditeľný bez prístupu k produkcii:** každé stiahnutie pošle `repository_dispatch` do súkromného repa `michalkalis/trubbo-triage` cez existujúci most (`apps/quiz-agent/app/triage/dispatch.py`, #218 — automatizácia pádov a spätnej väzby), kde z neho workflow urobí issue so štítkom `question-pulled`. Agent ho prečíta cez `gh issue list` bez produkcie; po rozhodnutí na stránke sa issue zavrie. Zdrojom pravdy ostáva tabuľka `question_pulls` a stránka. Mail ide navyše (existujúce odosielanie monitora).
- **Pevné sady v kóde (overené 2026-12-02):** denná výzva je uložená ako zoznam id v `DailyChallengeSet.question_ids` (JSONB na jazyk a deň, vylosovaný pri prvom hráčovi) a hrá sa cez `session.fixed_question_ids` a `_store.get(id)` bez filtra stavu, teda stiahnutie ju samo nezmení. Zdieľaný kvíz je uložený ako `SharedQuiz.question_ids`, ale `_next_fixed_question` každú otázku znova overí cez `shared_question()` filtrami relácie (`question_retriever.py:432-475`); keby stiahnutie menilo stav otázky, kamarát by ju nedostal. Preto oddelená tabuľka a parameter, ktorý `shared_question()` ani `_next_fixed_question` neodovzdávajú (nie vynechanie natvrdo v `_build_metadata_filters`, to by zasiahlo aj zdieľaný kvíz). Bežná hra si otázky ťahá po jednej: už zobrazená otázka ostáva, ďalšia vylosovaná stiahnutá byť nemôže. Kolá S deťmi s pevným zoznamom (`family/rounds.py`) sa správajú ako denná výzva.
- **Testerské nástroje:** nová položka je vo všetkých buildoch, hore v menu. „Send feedback“ a „Rate question“ ostávajú pod ňou, len pre testerov (`BuildChannel.debugSurfacesEnabled()`), App Store verzia ich naďalej nemá (#209).

## Kroky

| Krok | Čo | Náhľad |
|---|---|---|
| 255.1 | Server: tabuľka `question_reports` (migrácia), endpoint, limity, väzba na kvíz a odpoveď, `question_reported`, testy (cudzí kvíz, otázka mimo kvízu, limity, prepísanie) | nie |
| 255.2 | Appka: položka v menu na otázke aj výsledku, hárok s 8 dôvodmi + text/diktovanie, poďakovanie ako animácia (Reduce Motion: len prelínanie), odkladanie pri výpadku, čas rýchlej hry stojí pri otvorenom hárku, `question_report_opened`, texty sk/cs/en/uk, testy podľa #235 | **náhľad foundrovi pred zlúčením** (`/decide` so snímkami) |
| 255.3 | Stránka „Hlásenia“ vo webe quiz-pack-api s počtami a odkazom na kontrolu otázky | **náhľad foundrovi pred zlúčením** |
| 255.4 | Stiahnutie po 3 rôznych hráčoch: `question_pulls`, vynechanie len pri losovaní, zoznam „Stiahnuté, čaká na tvoje rozhodnutie“ s Vrátiť / Vyradiť, issue v trubbo-triage, mail. Testy: stiahnutá otázka sa ďalej objaví v už vylosovanej dennej výzve aj v existujúcom zdieľanom kvíze (rovnaké poradie), ale nie v novom losovaní bežnej hry ani v dennej sade ďalšieho dňa; samostatný test volá `shared_question()` na stiahnutú otázku a čaká ju späť (zlyhá, keby sa vynechanie presunulo natvrdo do `_build_metadata_filters`); Vrátiť ju znova pustí do losovania | hotové 2026-12-09 (founder schválil náhľad) |
| 255.5 | Bod za neuznanú odpoveď: pri dôvode „Moju odpoveď to neuznalo“ si hráč môže pripísať bod. Len hra sám; nie denná výzva (rebríček v #239, partia v dennej výzve), nie hra spolu. Riziko: hráč si „uzná“ hocičo; návrh: najviac 1× za kvíz, bod označený ako uznaný hráčom, hlásenie má prednosť na stránke. Prepočet cez existujúce opätovné vyhodnotenie (`is_regrade`) | hotové 2026-12-09 (founder: bez limitu, tlačidlo v poďakovaní) |

Poradie: server (255.1) → appka (255.2) → stránka „Hlásenia“ (255.3, môže ísť súbežne s appkou), potom stiahnutie po 3 hráčoch (255.4); bod za neuznanú odpoveď (255.5) až po súhlase.

## Slabé miesta

- Ukrajinský názov hárku („Познач питання“) je pri najväčšej veľkosti textu orezaný („Познач пи…“); pri predvolenej a svetlej sa zmestí. Prijaté 2026-12-06.

## Mimo rozsahu

- Odpoveď hráčovi („otázku, ktorú si nahlásil, sme opravili“).
- Automatická oprava otázky modelom; brány kvality rieši #238.
- Hlasový povel na hlásenie, nové tlačidlá na obrazovke otázky či výsledku.
- Hlásenia mimo kvízu (zoznam otázok dennej výzvy, prehľad na konci kvízu).

## Otázky pre foundera

Žiadne otvorené.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [x] **#255 — Hráči môžu nahlásiť problém s otázkou** (founder 2026-12-02) — App Store verzia: „Nahlás problém s otázkou“ len v menu „…“ na otázke a výsledku, 8 dôvodov zo skutočných hodnotení foundera (vrátane zdroja) + nepovinný text alebo diktovanie, poďakovanie animáciou; vlastný záznam hlásenia a stránka „Hlásenia“ s počtami na otázku; po 3 rôznych hráčoch stiahnutie z losovania (trvalý zoznam na stránke + issue v trubbo-triage + mail), pevné sady (denná výzva, zdieľaný kvíz, rozohraná hra) sa nemenia; bod za neuznanú odpoveď ako samostatný krok po náhľade — [plán](../issues/issue-255-question-report-for-players.md) 2026-12-09: 255.4 (stiahnutie otázky po 3 rôznych hráčoch, Vrátiť / Vyradiť na stránke „Hlásenia“) nasadené; 255.5 (bod za neuznanú odpoveď: tlačidlo v poďakovaní, bez limitu, značka „Uznané tebou“) zlúčené, server nasadený, appka príde s ďalším buildom. Všetky kroky hotové; neoverené naživo viď stav v pláne.
