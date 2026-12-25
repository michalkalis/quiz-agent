# #253 — Úvodné nastavenie pred hraním, jednoduchší Úvod, čas v rýchlej hre

**Triage:** enhancement · done
**Status:** 2026-12-25: úvodné nastavenie zrušené v #257 (Úvod ako nastavenie hry) 2026-12-08, pevný čas v rýchlej hre je v App Store. Predošlé označenie: enhancement · in-progress (nový úvod zlúčený 2026-12-06 v PR #1111, čaká na test foundera v appke)
**Stav 2026-12-08:** úvodné nastavenie pred hraním je zrušené v #257.6 (nový hráč ide rovno na Úvod); čas v rýchlej hre ostáva. Nižšie je história.
**Zdroj:** founder 2026-11-29 po teste buildu s #252 (Herný režim, Režim zvuku na Úvode); rozhodnutia na dvoch stránkach `/decide` (session quiz-agent-15), odpovede 2026-11-29/30.
**Nadväzuje:** #252 (Ukrajinčina a nastavenia na Úvode), #224.8 (rýchly kvíz), #243 (hlasová navigácia).

## Cieľ

Menej nastavení na Úvode. Hráč si na začiatku hrania prejde krátke nastavenie (od 12-02 sa dá preskočiť a pri prvom spustení nahrádza úvod), a tak sa dozvie, aké možnosti appka má. Rýchla hra má naozaj pevný čas a nedá sa pauznúť. V písomnej hre klávesnica nezakryje otázku.

## Rozhodnutia foundera (11-29 / 11-30)

| Téma | Rozhodnutie |
|---|---|
| Tvar | Tri kroky, každý na vlastnej obrazovke, nič predvyplnené. ~~Nedá sa preskočiť ani zavrieť.~~ Od 12-02 „Preskoč“ a tlačidlo dole, pozri nižšie. |
| Kedy | ~~Po ≥ 2 h mimo appky alebo~~ pri prvom otvorení v nový kalendárny deň (12-02: pravidlo 2 h zrušené), alebo keď sa ešte nikdy neukázalo. |
| Krok 1 | „Kto hrá?“ · „Tento telefón“ / „S deťmi“ / „Multiplayer“. Founder: otázka môže byť časom iná, zatiaľ nemá nápad. |
| Názov hry spolu | V appke ostáva „Hra spolu“ a karta „Spolu“; „Multiplayer“ je len voľba v kroku 1. |
| Krok 2 | „Rýchlo, alebo s vysvetlením?“ (variant M1). „Len správne alebo nesprávne“ NIKDY (znie ako pravda/nepravda). |
| Krok 3 | „Hlasom, alebo potichu?“ · „Hlasom“ / „Potichu“. Nahrádza názvy Audio hra / Písomná hra z #252. |
| Úvod | Ostáva Kategória, Jazyk, Náročnosť. Pod nimi samostatná karta „Ako hráš“ (vzor „Pravidlá hry“ v Hre spolu), ťuk otvorí panel so zvyškom. |
| Rýchla hra hlasom | Čas vyprší → otázka nesprávna, krátko správna odpoveď, ďalšia otázka. Žiadne „Premýšľaj ešte“ ani ponuka po tichu. Bez pauzy. Pri hre s vysvetlením pauza ostáva. |
| Rýchla hra potichu | Výber z možností 5 s, písanie 15 s, od zobrazenia otázky. Bez pauzy. |
| Denná výzva (12-01) | Pri „Rýchlo“ ide ako rýchla hra (odpočet, sama ďalej, bez pauzy), hlasom aj potichu; pri „S vysvetlením“ ostáva ako doteraz. „S deťmi“ rýchla nie je. 12-05 potvrdené: pauza pri „S vysvetlením“ ostáva (bez pevného času by jej odobratie férovosť nezabezpečilo), na karte sa nič nepíše. |
| Písomná hra | Klávesnica sa sama neotvorí; písanie otvorí existujúce tlačidlo „Napíš“. |
| Hlas | Nastavenie je len písané. |

## Rozhodnutia 2026-12-01 (po teste v TF)

Texty boli nejasné, nadpisy opakovali názvy volieb, nedalo sa vrátiť a samý text bol únavný. Tabuľka textov nižšie platí len pre 11-30.

- **Ovládanie:** tri obrazovky ostávajú; ťuk na voľbu ju vyberie a sám posunie ďalej (na poslednej dokončí), tlačidlo Ďalej/Hotovo zmizne. Potiahnutie späť = cesta späť (predchádzajúca voľba ostáva označená), dopredu len po už zodpovedaný krok. Bodky ostávajú, nič predvyplnené, bez zavretia. Reduce Motion bez posunu; VoiceOver má akciu „Späť“.
- **Texty (sk schválené):** Kto hrá? · „Klasická hra“ / Jeden telefón pre teba aj pre celú partiu. · S deťmi · Multiplayer. „Ako si zahráš?“ · „Na čas“ / Na odpoveď máš pár sekúnd, potom ide ďalšia otázka. · „Na pohodu“ / Po každej odpovedi sa dozvieš, prečo je to tak. „Audio režim“ · „Zapnutý“ / Appka číta otázky a odpovieš hlasom, bez rúk. Vybrať alebo napísať odpoveď môžeš aj tak. · „Vypnutý“ / Appka je ticho. Otázku si prečítaš a odpoveď vyberieš alebo napíšeš. (12-01; pri zapnutom sa dá ťukať aj písať, overené v kóde.) S deťmi / Ľahšie otázky a témy, ktoré bavia deti. Panel „Audio režim“ Zapnutý/Vypnutý, karta „Audio zapnuté/vypnuté“.
- **Štítky „kedy sa hodí“** len v krokoch 1 a 3 (v kroku 2 pôsobili násilne): Klasická hra „V aute“, „S partiou pri stole“; S deťmi „Doma na gauči“, „V aute“; Multiplayer „V jednej izbe“, „Aj na diaľku“; Áno, hlasom „V aute“, „Pri varení“, „Na prechádzke“; Nie, potichu „V MHD“, „Keď ostatní spia“.
- **Obrázky:** každá voľba dostane neskôr ilustráciu vľavo (štýl sa vyberá, nie systémové ikony); riadok na ňu má miesto, zatiaľ žiadna.
- **Štýl ilustrácií (12-01):** dvojfarebná tlač, každá voľba vlastnou farbou appky + tmavomodrý dotlač; Apple systémové ikony a emoji sady founder zamietol. Zdroje v `docs/design/illustrations/start-setup/`; v tmavom režime vlastné tmavé verzie (bez dlaždice, 12-01). Štítky tečú v riadku a zalomia sa (12-01).
- **Úvod:** panel a karta „Ako hráš“ používajú rovnaké názvy (Klasická hra / S deťmi, Na čas / Na pohodu, Hlasom / Potichu). Denná výzva na Úvode ako jeden kompaktný riadok; Jazyk a Náročnosť sa presúvajú do panela „Ako hráš“ (druhý PR).

## Rozhodnutia 2026-12-02 (founder: „musí sa dať preskočiť, inak to bude otravovať“)

- **Preskoč** vpravo hore na každom kroku (obyčajný systémový text v riadku s logom; obrazovka nemá navigačný panel). Nastavenia ostanú, aké boli (na novej inštalácii predvolené: Klasická hra, Na pohodu, Audio zapnuté), dnes sa už neukáže.
- **Tlačidlo dole** na každom kroku: „Ďalej“, na poslednom „Hotovo“; nestačí len potiahnutie. Pri prvom spustení vypnuté, kým nie je výber.
- **Prvé spustenie = nastavenie** namiesto dvoch strán úvodu (mikrofón, hlasové povely). Mikrofón sa pýta až pri „Audio režim: zapnutý“ (text o mikrofóne nad tlačidlom, potom systémová otázka); odmietnutý → audio vypnuté na mieste, text s odkazom do Nastavení, „Hotovo“. Kto preskočí alebo zvolí vypnuté, mikrofón sa pýta na začiatku prvého hlasového kvízu (existujúce správanie). Rozpoznávanie reči až pri zapnutí povelov v lište počúvania („Zapnúť“).
- **Upozornenie na AI služby** (App Review 5.1.2(i), #209) je na prvom kroku prvého spustenia nad tlačidlom s odkazom na Zásady; odchod z kroku (výber, Ďalej, Preskoč) je súhlas a zapíše sa ako doteraz. Odkaz od kamaráta čaká na súhlas. Plné znenie ostáva v Nastaveniach.
- **Vracajúci sa hráč:** posledné voľby predvybrané, najviac raz denne pri prvom otvorení. Nikdy hneď po prvom spustení.
- **Spätný krok:** dve preskočenia za sebou → systémová otázka „Už nezobrazovať?“ (Áno / Teraz nie). Dvakrát za sebou rovnaké voľby ako predtým → prestane sa ukazovať samo. ~~Prepínač „Pýtať sa na začiatku každého dňa“ v paneli „Ako hráš“~~ zrušený 12-03, pozri nižšie.
- **Aktualizácia:** kto nastavenie už dokončil, nedostane ho znova; kto mal len starý úvod, dostane ho raz ako vracajúci sa (bez upozornenia na AI, súhlas už dal).
- **„Zobraz úvod znova“** v Nastaveniach ukáže nastavenie.
- **Analytika:** `start_setup_shown` (first / update / new_day / manual), `start_setup_step_viewed`, `start_setup_skipped`, `start_setup_completed` (+ `changed`), `start_setup_auto_show_changed`, `mic_permission_asked`; serverový zoznam aj `docs/product/analytics-events.md`. `onboarding_finished` sa už neposiela (len staršie buildy); prvé spustenie meria `start_setup_shown` s `trigger=first` a jeho koniec `start_setup_completed` alebo `start_setup_skipped`.

## Rozhodnutia 2026-12-03 (founder schválil náhľad: prvé spustenie, návrat + „už nezobrazovať“, samo prestane po dvoch rovnakých voľbách)

- **Žiadny prepínač** „Pýtať sa na začiatku každého dňa“ („netreba zahlcovať užívateľa ďalším nastavením“). Ostáva len automatika: nový deň, otázka po dvoch preskočeniach, koniec po dvoch rovnakých voľbách. Uložený príznak a migrácia ostávajú; `start_setup_auto_show_changed` už len never_again / same_choices.
- **Text pod „Už nezobrazovať?“:** sk „Spôsob hry zmeníš kedykoľvek v časti Ako hráš.“ · cs „Způsob hry změníš kdykoli v části Jak hraješ.“ · en „You can change how you play anytime under How you play.“ · uk „Спосіб гри зміниш будь-коли в розділі «Як граєш».“
- **Mikrofón vždy najprv cez naše vysvetlenie:** v nastavení ťuk na „Audio režim: zapnutý“ ostane na kroku, ukáže text o mikrofóne a tlačidlo dole sa zmení na „Povoľ mikrofón“; až ono vyvolá systémovú otázku. Kto nastavenie preskočil alebo zvolil vypnuté, pri prvom hlasovom kvíze dostane panel „Mikrofón“ s tým istým textom a „Povoľ mikrofón“, až potom sa pýta systém. Odmietnutie ako doteraz.

## Texty (sk · cs · en, po dvoch nezávislých kontrolách podľa `docs/design/copy-style.md`)

| Kde | sk | cs | en |
|---|---|---|---|
| Krok 1 nadpis | Kto hrá? | Kdo hraje? | Who's playing? |
| Tento telefón | Tento telefón · Hráš ty, pokojne aj s ľuďmi okolo | Tento telefon · Hraješ ty, klidně i s lidmi kolem | This phone · You play, with people around if you like |
| S deťmi (existujúci popis) | S deťmi · Odpovedáš ty, deti hádajú s tebou. | S dětmi · Odpovídáš ty, děti hádají s tebou. | With kids · You answer, the kids guess along with you. |
| Multiplayer (existujúci popis) | Multiplayer · Každý odpovedá na svojom telefóne. | Multiplayer · Každý odpovídá na svém telefonu. | Multiplayer · Everyone answers on their own phone. |
| Krok 2 nadpis | Rýchlo, alebo s vysvetlením? | Rychle, nebo s vysvětlením? | Fast or with explanations? |
| Rýchlo | Rýchlo · Otázka za otázkou, skóre na konci | Rychle · Otázka za otázkou, skóre na konci | Fast · Question after question, score at the end |
| S vysvetlením | S vysvetlením · Po každej otázke sa dozvieš prečo | S vysvětlením · Po každé otázce se dozvíš proč | With explanations · After each question you learn why |
| Krok 3 nadpis | Hlasom, alebo potichu? | Hlasem, nebo potichu? | By voice or quietly? |
| Hlasom | Hlasom · Počúvaš a odpovedáš nahlas | Hlasem · Posloucháš a odpovídáš nahlas | By voice · You listen and answer out loud |
| Potichu | Potichu · Čítaš a píšeš, bez zvuku | Potichu · Čteš a píšeš, bez zvuku | Quietly · You read and type, no sound |
| Tlačidlá | Ďalej · Hotovo | Dál · Hotovo | Next · Done |
| Karta na Úvode | Ako hráš · „Rýchlo · Hlasom · 8 otázok“ (plurály) | Jak hraješ | How you play |

Ukrajinčina (beta): preložiť podľa pravidiel 21 až 26 v `copy-style.md`, prejde CI copy-review.

## Správanie

- **Krok 1:** „S deťmi“ len keď je rodinný režim dostupný, „Multiplayer“ len keď je Hra spolu zapnutá; inak menej volieb (ak ostane jediná voľba, krok sa vynechá).
- **Multiplayer:** kroky 2 a 3 sa preskočia, otvorí sa karta Spolu (pravidlá nastaví hostiteľ ako doteraz).
- **S deťmi:** hneď po ňom krok „Koľko rokov majú deti?“ (pracovný názov; vekové skupiny a uloženie ako Vek na Úvode, 12-01), krok 2 sa preskočí (rýchla hra pre rodinné kolá neplatí), krok 3 sa spýta; Úvod v rodinnom režime s vybraným vekom.
- **Multiplayer:** Hra spolu tempo ani zvuk z nastavenia neberie (pravidlá dáva hostiteľ v lobby), preto nastavenie hneď končí a otvorí kartu Hra spolu.
- **Prepínač „Kvíz | S deťmi“ z Úvodu zmizne**; „Kto hrá“ (Tento telefón / S deťmi) je aj v paneli „Ako hráš“, aby sa dalo prepnúť bez čakania.
- **Panel „Ako hráš“:** Kto hrá, Herný režim (Rýchlo / S vysvetlením), Režim zvuku (Hlasom / Potichu), Počet otázok. Rovnaké slová ako v nastavení.
- **Bez nastavenia:** otvorenie odkazu na kvíz od kamaráta, pozvánka, CarPlay, bežiaci kvíz. Prvé spustenie je od 12-02 samo nastavením.
- **Analytika** (founder 10-29): zobrazenie a dokončenie nastavenia s voľbami, otvorenie panela, vypršaný čas v rýchlej hre.

## Kroky

| # | Čo | PR |
|---|---|---|
| 253.1 | Písomná hra bez automatickej klávesnice; rýchla hra: pevný čas (hlasom podľa času na premýšľanie, potichu 5 s výber / 15 s písanie), po čase nesprávne a ďalšia, bez pauzy; testy s injektovaným časom | fix |
| 253.2 | Úvodné nastavenie (3 kroky, pravidlo 2 h / nový deň), Úvod s kartou „Ako hráš“ a panelom, premenovanie hodnôt, analytika, snímky | feat |

## Stav

- 2026-11-30: rozhodnutia hotové; 253.1 (pevný čas v rýchlej hre, bez automatickej klávesnice) a 253.2 (úvodné nastavenie a karta „Ako hráš“) sa robia paralelne.
- 2026-11-30: 253.1 (pevný čas v rýchlej hre, bez automatickej klávesnice) zlúčené v PR #1023, 253.2 (úvodné nastavenie a karta „Ako hráš“) v PR #1022; analytika nasadená na server. Otvorené pre foundera: či pevný čas platí aj pri čase na premýšľanie „bez limitu“, po minutí hlasových odpovedí a po „zopakuj“. Server zatiaľ ukladá vypršaný čas ako preskočenú otázku, appka ho ráta ako nesprávny.
- 2026-12-02: náhľad „Preskoč“, tlačidla dole, nastavenia namiesto úvodu a spätného kroku vo vetve `feat/253-start-setup-skip`, obrázky v `docs/artifacts/254-previews/start-setup-v2/`; čaká na schválenie foundera.
- 2026-12-02: s deťmi aj „Na čas“ (founder): nastavenie s deťmi Kto → vek → tempo → zvuk, karta a panel „Ako hráš“ ukazujú tempo aj s deťmi; rýchla hra s deťmi má dlhší čas podľa veku (10–12 ×1,5, 7–9 ×2, 4–6 ×3: výber 8/10/15 s, písanie 23/30/45 s, hlasom čas na premýšľanie a na začatie odpovede rovnako), jedno miesto `quickTimeScale`; „Na pohodu“ s deťmi bez zmeny.
- 2026-12-03: founder náhľad schválil; zapracované rozhodnutia 12-03 (bez prepínača, nový text otázky, mikrofón až po našom vysvetlení), vetva prebázovaná na `main`, snímky a RS-49a–h aktualizované. Ďalej: push a PR. Text otázky „Už nezobrazovať?“ môže ešte dostať inú formuláciu.
- 2026-12-03: kontrola textov (pravidlá 3 a 22 v `copy-style.md`): „Preskoč“ / „Přeskoč“ / «Пропусти» v rozkazovacom spôsobe, nie neurčitok.
- 2026-12-03: vetva zlúčená s `main` po PR #1062 (s deťmi aj „Na čas“): s deťmi Kto → vek → tempo → zvuk, s Preskoč, tlačidlom dole a mikrofónom po našom vysvetlení.
- 2026-12-06: nový úvod (nastavenie namiesto onboardingu, „Preskoč“, tlačidlo dole, bez prepínača, mikrofón až po našom vysvetlení) zlúčený v PR #1111, server s novými udalosťami nasadený. Slabé miesta: hlasový štart v CarPlay čaká na vysvetlenie mikrofónu na telefóne; odsunutie vysvetlenia mikrofónu sa ráta ako prečítané.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#253 — Úvodné nastavenie pred hraním a čas v rýchlej hre** (founder 2026-11-29) — 3 kroky pri každom novom hraní (kto hrá, Na čas/Na pohodu, Audio režim; 12-01 ťuk posunie, potiahnutie späť, nové texty, s deťmi krok veku), Úvod s kartou „Ako hráš“ (12-01 aj Jazyk a Náročnosť, denná výzva ako jeden riadok), rýchla hra s pevným časom a bez pauzy, písomná hra bez automatickej klávesnice; ilustrácie volieb hotové (PR #1048), denná výzva bez dátumu s odmenou a odohranými dňami (PR #1049); s deťmi aj „Na čas“ s dlhším časom podľa veku (12-02); 12-03 founder schválil „Preskoč“, nastavenie namiesto úvodu a spätný krok (bez prepínača, mikrofón až po našom vysvetlení), `onboarding_finished` nahrádza `start_setup_shown`/`start_setup_completed`/`start_setup_skipped`, zlúčené 12-06 v PR #1111, čaká na test foundera v appke — [plan](../issues/issue-253-start-setup-and-quick-timing.md)
