# #255 — Hráči môžu nahlásiť problém s otázkou

**Triage:** enhancement · ready-for-agent
**Status:** 2026-12-02: plán podľa rozhodnutí foundera; dve otázky pre foundera nižšie. Nič nepostavené.
**Zdroj:** founder 2026-12-02 (session s rozhodnutiami k hláseniu otázok).
**Nadväzuje:** #155 (hodnotenie otázky v appke pre testerov), #109 (hlasová spätná väzba v bete), #209 (App Store verzia bez testerských prvkov), #238 (brány kvality otázok), #235 (testy mimo bezproblémového priebehu).

## Cieľ

Hráč v App Store verzii nahlási zlú otázku dvoma ťuknutiami, aj keď šoféruje. Founder vidí hlásenia na jednom mieste, zoradené podľa toho, koľko rôznych hráčov nahlásilo tú istú otázku, a zlú otázku stiahne z hry.

**Hotovo** = položka v menu „…“ na obrazovke otázky aj výsledku vo všetkých buildoch; hlásenie sa uloží s otázkou, kvízom, jazykom, buildom a odpoveďou hráča; prehľad pre foundera s počtami; testy pomalej siete, výpadku a chyby servera; udalosť analytiky.

## Rozhodnutia foundera (2026-12-02)

- **Kde:** len v menu „…“ hore na obrazovke otázky (to isté menu je aj na výsledku). Žiadne nové tlačidlá na otázke ani výsledku. Dôvod: v rýchlej hre sa odpoveď hneď neukáže, hlásenie musí ísť priamo z otázky.
- **Čo:** dôvody na ťuknutie + nepovinný text, napísaný alebo nadiktovaný. Dôvody zo skutočných problémov, ktoré founder hodnotil a hlásil („pokojne aj viac“), vrátane problému so zdrojom.
- **Po odoslaní:** krátke poďakovanie ako animácia, ktorá sama zmizne (nie obrazovka na zatvorenie).
- **Bod za neuznanú odpoveď** „dáva zmysel“: samostatný druhý krok, vlastný náhľad a jeho súhlas, len hra sám (255.5).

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
- **Testerské nástroje:** nová položka je vo všetkých buildoch, hore v menu. „Send feedback“ a „Rate question“ ostávajú pod ňou, len pre testerov (`BuildChannel.debugSurfacesEnabled()`), App Store verzia ich naďalej nemá (#209).

## Kroky

| Krok | Čo | Náhľad |
|---|---|---|
| 255.1 | Server: tabuľka `question_reports` (migrácia), endpoint, limity, väzba na kvíz a odpoveď, `question_reported`, testy (cudzí kvíz, otázka mimo kvízu, limity, prepísanie) | nie |
| 255.2 | Appka: položka v menu na otázke aj výsledku, hárok s 8 dôvodmi + text/diktovanie, poďakovanie ako animácia (Reduce Motion: len prelínanie), odkladanie pri výpadku, `question_report_opened`, texty sk/cs/en/uk, testy podľa #235 | **náhľad foundrovi pred zlúčením** (`/decide` so snímkami) |
| 255.3 | Stránka „Hlásenia“ vo webe quiz-pack-api s počtami a odkazom na kontrolu otázky | **náhľad foundrovi pred zlúčením** |
| 255.4 | Čo sa stane pri viac hláseniach na jednu otázku (podľa odpovede na otázku 1) | **náhľad foundrovi pred zlúčením** (ukážka mailu) |
| 255.5 | Bod za neuznanú odpoveď: pri dôvode „Moju odpoveď to neuznalo“ si hráč môže pripísať bod. Len hra sám; nie denná výzva (rebríček v #239, partia v dennej výzve), nie hra spolu. Riziko: hráč si „uzná“ hocičo; návrh: najviac 1× za kvíz, bod označený ako uznaný hráčom, hlásenie má prednosť na stránke. Prepočet cez existujúce opätovné vyhodnotenie (`is_regrade`) | **najprv náhľad a súhlas foundera, až potom stavba** |

Poradie: server (255.1) → appka (255.2) → stránka „Hlásenia“ (255.3, môže ísť súbežne s appkou), potom viac hlásení na otázku (255.4); bod za neuznanú odpoveď (255.5) až po súhlase.

## Mimo rozsahu

- Odpoveď hráčovi („otázku, ktorú si nahlásil, sme opravili“).
- Automatická oprava otázky modelom; brány kvality rieši #238.
- Hlasový povel na hlásenie, nové tlačidlá na obrazovke otázky či výsledku.
- Hlásenia mimo kvízu (zoznam otázok dennej výzvy, prehľad na konci kvízu).

## Otázky pre foundera

1. **Viac hlásení na jednu otázku:** stačí ti mail, keď otázku nahlásia 3 rôzni hráči, alebo ju má appka pri 3 hláseniach rovno stiahnuť z hry do tvojej kontroly? Návrh: stiahnuť + mail (pri chybe v otázke ju zatiaľ uvidia ďalší hráči).
2. **Rýchla hra:** má čas bežať aj počas hlásenia (hlásenie patrí otázke, pri ktorej si menu otvoril; ak čas vyprší, otázka je neodpovedaná), alebo sa hra na ten čas zastaví? Návrh: zastaví sa, kým je hárok otvorený (hárok zakryje otázku, takže sa nedá získať čas na premýšľanie nad ňou).
