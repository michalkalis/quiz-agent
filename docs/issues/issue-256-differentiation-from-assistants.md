# #256 — Odlíšenie od AI asistentov: hra spolu, viditeľné overenie, pamäť otázok

**Triage:** enhancement · ready-for-human
**Status:** 2026-12-30: limit len na hlas je zapnutý aj pre App Store (verzia 1.4 a novšia, 100 hlasových odpovedí zadarmo). Ostáva skúška hry spolu na dvoch telefónoch. Predošlé označenie: enhancement · ready-for-agent
**Founder:** 2026-12-03 (session quiz-agent-eb, dve stránky /decide)
**Súvisí:** [#212 — Hra spolu](issue-212-multiplayer-same-room.md) · [#217 — Verejné vydanie v App Store](issue-217-app-store-launch.md) · [#229 — audit vyhľadávania a duplicít](issue-229-vector-search-dedup-audit.md) · [#238 — kontroly kvality otázok](issue-238-question-qa-gates.md) · [#182 — hranie balíka po dávkach](issue-182-incremental-pack-play.md) · rešerš [ai-assistants-quiz-competition-2026-11-07](../research/ai-assistants-quiz-competition-2026-11-07.md)

## Prečo

Obava foundera: prečo platiť za Trubbo, keď kvíz na ľubovoľnú tému spraví ChatGPT, Claude alebo Gemini hlasom, dnes už aj v CarPlay. Prieskum 2026-12-03 (tri vetvy: náš produkt, schopnosti asistentov, trh):

- Samotné „hlasom v aute“ nás neodlišuje. Platené sólo „viac otázok“ je najľahšie nahraditeľné.
- Asistenti nemajú: spoločnú hlasovú hru so skóre, hru bez zadávania, spoločný denný rituál, otázky so zdrojom, pamäť odohraných otázok.
- Dôkazy sú slabé na obe strany; vlastné čísla o platení a návratnosti nemáme.

## Rozhodnutia foundera (2026-12-03)

| Téma | Rozhodnutie |
|---|---|
| Hra spolu vo verejnej verzii | Áno, hneď ako je 1.3 vonku. |
| Zarábanie na hre spolu | Žiadny nový nákup. Otázky z limitu hostiteľa (M1 z #212 platí). Zastavenie hry s ponukou odpadlo druhým rozhodnutím (256.5). Veľkosť partie, doplnky len pre Plus, „večer pre partiu“: až keď budú čísla. |
| Nákupy | „Už teraz ich je možno príliš veľa, takže určite nič nepridávať.“ |
| Zdôrazniť | Overenie viditeľné v hre + jedno tvrdenie o overovaní všade. App Store vedený hrou spolu „možno až časom“. Séria na sociálne siete o chybách AI: nie. |
| Vlastný balík | Ostáva. Ponúknuť „pre partiu“ pri zakladaní hry spolu, umiestnenie čaká na druhú stránku. |
| Pamäť otázok | Na serveri, aby sa neopakovali ani po výmene telefónu. |
| Limit | Nehlasové otázky sa nemajú rátať, hrať neobmedzene; grant ElevenLabs („EL“) dovoľuje hráčov na začiatku dotovať. Presné nastavenie čaká na druhú stránku. |
| Test ochoty platiť s piatimi ľuďmi | Teraz nie. |

## Stav dnes (overené 2026-12-03)

- Hra spolu je vo verejnej verzii 1.3 zapnutá (prepínač `multiplayer_enabled_app_store` je na produkcii zapnutý, overené cez `/app-config`).
- Limit: zadarmo 150 otázok mesačne, z toho najviac 30 hlasových odpovedí; Plus 1 000. Mimo limitu: denná výzva, vlastné balíky, zdieľaný kvíz. V hre spolu sa ráta len hostiteľ.
- Keď hostiteľovi dôjde limit, hra spolu skončí (`finished_reason=usage_limit`), bez pauzy a bez ponuky; hostia nevidia dôvod. Ani hra sám po nákupe nepokračuje v tej istej hre.
- Odohrané otázky si pamätá telefón (posledných 5 000, posiela ich pri štarte). Hostiteľ v hre spolu posiela svoje, hostia nič. Na serveri nie je trvalý záznam okrem analytických udalostí.
- Na karte výsledku je odkaz „zdroj“; nič nehovorí „overené“. Verejná verzia dostáva z knižnice len schválené otázky; otázky vlastného balíka ostávajú `pending_review` a prešli kontrolou faktov pri výrobe balíka.
- Tvrdenie o overovaní je na webe a v App Store už zjednotené („každú otázku pred hrou overíme podľa zdrojov“ + „výnimočne sa môže objaviť chyba“). Appka má len vetu v Nastaveniach „…môžu obsahovať nepresnosti“.
- Počty overených a vyradených otázok na objednávku balíka sa neukladajú v podobe, ktorú by appka vedela zobraziť.
- Vlastný balík v hre spolu: len hotový balík hostiteľa, za prepínačom `shared_quiz_enabled` (na produkcii zapnutý). Objednať nový pri zakladaní hry sa nedá.

## Úlohy

### 256.1 Pamäť odohraných otázok na serveri (backend)

Server si pre každého hráča pamätá otázky, ktoré mu podal, a pri výbere ďalších ich vynechá spolu so zoznamom z telefónu.

- Nová tabuľka (hráč, otázka, kedy), jeden riadok na dvojicu; zápis v mieste, kde sa otázka podáva hráčovi (hra sám aj hra spolu, v hre spolu pre hostiteľa aj každého hosťa). Otázky vlastných balíkov a dennej výzvy sa nezapisujú (hrajú sa zámerne opakovane alebo sú pre všetkých rovnaké).
- Pri štarte hry a pri zisťovaní dostupnosti sa história hráča zlúči so zoznamom z telefónu; v hre spolu aj história hostí. Strop ako v telefóne (posledných 5 000 na hráča).
- Pri prihlásení cez Apple sa história anonymného hráča presunie na účet rovnakou cestou ako ostatné údaje.
- Správanie pri vyčerpanej knižnici ostáva dnešné.
- Hotovo, keď: test, ktorý bez zmeny padá — hráč dostane v druhej hre bez zoznamu z telefónu otázku z prvej hry; po zmene nie. Rovnaký test pre hosťa v hre spolu a pre presun pri prihlásení. Výber otázok sa merateľne nespomalí (jeden dopyt na štart).
- Bez zmeny appky; API sa nemení.

### 256.2 „Overené“ na karte výsledku (backend + appka)

- Server posiela pri otázke nové nepovinné pole, či otázka prešla kontrolou faktov. Pravdivo: len keď o tom existuje záznam (schválenie cez kontroly so zdrojom, resp. kontrola faktov pri výrobe balíka). Otázka bez záznamu pole nemá.
- Appka pri takej otázke ukáže „Overené · zdroj“ namiesto „zdroj“ (sk/cs/en/uk), inak ostáva „zdroj“.
- Veta v Nastaveniach sa zjednotí s App Store: otázky overujeme podľa zdrojov, výnimočne sa môže objaviť chyba.
- Hotovo, keď: test na serveri, že neoverená otázka pole nedostane; textové snímky výsledku v troch jazykoch; kontrola textov prejde.

### 256.3 „Overili sme N, vyradili M“ pri vlastnom balíku (quiz-pack-api + appka)

- Výroba balíka ukladá na objednávku počet otázok, ktoré prešli kontrolou faktov, a počet vyradených; stav objednávky ich posiela appke.
- Obrazovka hotového balíka ukáže jednu vetu s číslami, až keď je balík celý. Bez čísel (staršie objednávky) sa veta neukáže.
- Hotovo, keď: test na počty pri bežnom a pri neúplnom behu; textová snímka obrazovky.

### 256.4 Hra spolu vo verejnej verzii — hotovo, bez zásahu

Overené 2026-12-03 na produkcii (`/app-config`): `multiplayer_enabled_app_store` je už zapnutý, rovnako `shared_quiz_enabled` (vlastný balík v hre spolu) a `orders_enabled`. 1.3 je podľa auditu App Store Connect z 2026-12-03 `READY_FOR_SALE`. Hra spolu je teda vo verejnej 1.3 viditeľná; staršie poznámky (#217) o skrytí už neplatia.

### 256.5 Limit len na hlas

Rozhodnutia foundera 12-03 (druhá stránka):

| Téma | Rozhodnutie |
|---|---|
| Hra sám | Bez hlasu neobmedzene, limit len na hlasové odpovede. „Na začiatku všetko neobmedzene“ možno časom. |
| Zadarmo | 100 hlasových odpovedí mesačne. |
| Plus, balík 100 | Pridávajú hlasové odpovede (Plus 1 000 mesačne, balík 100). |
| Hra spolu | Rátajú sa len hlasové odpovede hostiteľa: „bolo by fajn podporovať hru spolu“. Otázky hry spolu sa nerátajú nikomu. |
| Balík 100 otázok | Cena 1,99 € (z 2,99 €). |

Dôsledok: zastavenie hry spolu s ponukou (prvá stránka) odpadá. Hra spolu sa pre limit nezastaví; hostiteľ bez hlasových odpovedí odpovedá ťuknutím alebo písaním ako pri hre sám.

#### Ako to funguje dnes (overené v kóde 2026-12-03)

- Celkový limit otázok: jeden bod spotreby pri podaní otázky (hra sám aj hra spolu, v hre spolu platí hostiteľ). Poradie: denný bonus z dennej výzvy → mesačný počet → kredity z balíka 100 → odmietnutie.
- Hlasový strop platí len pre hráčov zadarmo bez kreditov. Plus a ktokoľvek s aspoň jedným kreditom má hlas bez obmedzenia. Počíta sa len použiteľný prepis, raz na otázku.
- Mimo oboch limitov: vlastné balíky, zdieľaný kvíz, denná výzva; rodinné kolá sa rátajú, ale nikdy neprerušia.
- Hlasové odpovede v hre spolu hlasovým stropom neprechádzajú vôbec.
- Vydaná 1.3 pri vyčerpanom hlase nechá hrať ďalej písaním alebo ťuknutím a raz mesačne to oznámi s odkazom na Plus. Čísla na Úvode, v Nastaveniach a na ponuke Plus sú v „otázkach“ a berú sa zo servera; „1 000 otázok mesačne“ je v appke napevno.
- Prepínače nevedia vyjadriť „bez limitu“ (minimum 1, maximum 100 000).

#### Cieľový model

| | Bez hlasu | Hlasové odpovede mesačne |
|---|---|---|
| Zadarmo | neobmedzene | 100 |
| Plus | neobmedzene | 1 000 |
| Balík 100 | — | +100, nevypršia, míňajú sa až po mesačnom počte |
| Hra spolu | neobmedzene pre všetkých | hostiteľovi sa rátajú jeho hlasové odpovede, hosťom nič |

Výnimky ostávajú (vlastné balíky, zdieľaný kvíz, denná výzva, rodinné kolá bez prerušenia). Odmena z dennej výzvy sa mení z „otázok navyše dnes“ na „hlasové odpovede navyše dnes“ (predpoklad, potvrdiť s founderom).

#### Postup (po dvoch kolách nezávislej kontroly návrhu 2026-12-03)

Prvý návrh (jeden prepínač pre všetkých a hlasové čísla v starých poliach „otázky“ pre staršie buildy) kontrola zamietla: stav hráča sa pýta mimo hry, kde server nevie, aký build sa pýta; vydaná 1.3 si mikrofón zamyká sama podľa hlasových polí, takže by majiteľ kreditov nemohol kredit minúť hlasom; a verzia 1.2 by ostala úplne bez limitu. Preto jednoduchšie:

**Starší build ostáva na dnešných pravidlách, nový model dostane až nová verzia appky.** Žiadne prekladanie čísel.

- **256.5a Hneď, len prepínačmi (pre vydané verzie):** `free_monthly_voice_answers` 30 → 100 a `free_monthly_questions` 150 → 500 (návrh; potvrdiť s founderom). Vydaná 1.3 potom ukazuje „ešte N z 500 otázok zadarmo“ a „Hlasom: ešte N z 100“, čo je pravdivé a blízko rozhodnutiu. Hra spolu sa pri 500 otázkach hostiteľa prakticky nezastaví.
- **256.5b Server: model len na hlas pre nové buildy.** Nový model sa vyberá pri každej požiadavke podľa čísla buildu v hlavičke, ktorú appka posiela vždy (aj pri otázke na stav hráča); hranica je prepínač najnižšieho buildu ako pri dennej výzve, chýbajúca alebo nečitateľná hlavička znamená staré pravidlá. Celé je to za prepínačom `voice_only_limit`. Pre nový build: kontrola celkového limitu sa preskočí (hra sám, hra spolu, dostupnosť), ale podané otázky sa ďalej počítajú samostatným zápisom, ktorý len zvýši počet a nikdy neminie denný bonus ani kredit (dnešný bod spotreby robí oboje, preto sa nepoužije; test: otázka nového buildu nad limit nechá kredity aj bonus nedotknuté); hlasový strop platí aj pre Plus (`plus_monthly_voice_answers`, predvolene 1 000); hlasová odpoveď nad mesačný počet minie jeden kredit, pričom záznam o minutí je v knihe kreditov jedinečný na odpoveď (nový stĺpec s kľúčom odpovede, jedinečný index, migrácia; zápis pod tým istým zámkom ako dnes), takže opakované odoslanie ani po dennom čistení počítadiel neminie druhý; denný bonus sa pripočíta k dnešnému hlasovému počtu. Stav pre appku v nových nepovinných poliach v hlasových jednotkách (zostatok vrátane kreditov a bonusu).
- **256.5c Server: hra spolu pre nové buildy.** Keď je hostiteľ na novom builde: otázky sa mu nerátajú a hra pre limit nekončí; hlasová odpoveď prejde hlasovým stropom len vtedy, keď odpovedá sám hostiteľ (odpoveď hosťa hostiteľa nikdy nezaťaží). Vydaná 1.3 hlasové odmietnutie v miestnosti zvláda prepnutím na písanie.
- **256.5d Appka (ďalšia verzia).** Úvod, Nastavenia, ponuka Plus, balík 100, koniec kola, denná výzva a texty hry spolu hovoria o hlasových odpovediach; riadok s hlasom vidí aj Plus. Keď server nové polia neposiela (prepínač vypnutý), appka ukáže dnešné počty otázok, nie prázdny stav; testovať obe polohy. Návrh textov a obrazoviek pôjde founderovi na stránku pred stavbou.
- **256.5e Zapnutie.** `voice_only_limit` po nasadení servera, ešte pred vydaním novej verzie (nikoho sa netýka, kým nemá nový build). Návrat späť = vypnúť tento jeden prepínač; minuté kredity sa nevracajú (odpovede boli doručené).
- **Cena balíka 100:** 1,99 € cez krok cien v App Store Connect (PR #1101), nezávisle od zvyšku.

Riziká: hráči na staršej verzii majú do aktualizácie celkový limit (500) a hru spolu z limitu hostiteľa; majiteľ kreditov má na staršej verzii hlas bez limitu ako dnes a na novej míňa kredit po jednej hlasovej odpovedi (kredity však už nemíňa na otázky bez hlasu); knižnica je konečná a s vyšším limitom sa minie skôr (pravidlo o primeranom používaní ostáva).

### 256.6 Vlastný balík pre partiu

Founder 12-03: riadok „Vlastná téma pre túto partiu“ ako prvý v Mojich balíkoch v „Čo hráme“ (variant A). Otvorí dnešnú objednávku balíka.

- 256.6a Riadok a objednávka zo zakladania hry spolu; po objednaní sa balík v zozname objaví a po dokončení sa dá vybrať (dnešné správanie).
- 256.6b Štart hry spolu po prvej dávke otázok (dnes len hotový balík): server aj appka.

## Postup (2026-12-05)

| Úloha | Stav |
|---|---|
| 256.1 Pamäť odohraných otázok na serveri | hotovo, nasadené (PR #1102) |
| 256.2 „Overené · zdroj“ na výsledku | hotovo, server nasadený (PR #1105); appka v ďalšej verzii |
| 256.3 Počty overených a vyradených pri vlastnom balíku | hotovo, pack-api nasadené (PR #1104); appka v ďalšej verzii |
| Balík 100 otázok za 1,99 € | hotovo v App Store Connect aj v appke (PR #1101) |
| 256.5a Dočasné čísla pre vydanú verziu | zrušené: founder 12-04 „na produkcii vo verzii v App Store nič nemeniť“ |
| 256.5b, 256.5c Server: limit len na hlas, hra spolu, denná odmena ako hlas | hotovo, nasadené, vypnuté (PR #1103, #1106, #1107, #1113) |
| 256.5d Appka: texty a obrazovky | hotovo (PR #1114 karta na Profile, #1131 menšia karta „87/100“, #1135 oznam v hre „Viac hlasu“ + upozornenie pre Plus, #1137 ponuka, „Hlasový balík 100“, denná výzva, hra spolu, sk „ťuknúť“). Rozhodnutia foundera 12-04: počítadlo len na Profile, na Domove nič |
| 256.5e Zapnutie | hotovo 2026-12-30 (founder: „Zapni ho hneď“): prepínač bez hornej hranice buildu; web a podmienky opravené, popis v App Store ide s ďalšou verziou. `room_partial_pack_min_build` ostáva vypnutý |
| 256.6a Riadok „Vlastná téma pre túto partiu“ | hotovo (PR #1109); udalosť `pack_order_opened` je na serveri povolená a nasadená |
| 256.6b Štart hry spolu po prvej dávke | server hotový, nasadený, vypnutý (PR #1129, prepínač `room_partial_pack_min_build`, pole `awaiting_question`, pokračuje len telefón hostiteľa); appka hotová (PR #1133); zapnúť po vydaní novej verzie prepínačom `room_partial_pack_min_build` |

Preklikané 12-05 v simulátore proti miestnemu serveru so zapnutými prepínačmi (snímky `docs/artifacts/256-clickthrough/`): karta na Profile, oznam „Viac hlasu“ a ponuka, upozornenie pre Plus s oboma tlačidlami, denná výzva, hra spolu na balíku, ktorý sa tvorí (hosť cez volania na server), riadok „Vlastná téma pre túto partiu“, „Overené · zdroj“. Preklikanie našlo chybu: po dočítaní otázky appka preskakovala kontroly pred mikrofónom (Plus nedostal upozornenie, hráčovi zadarmo bežalo odpočítavanie); opravené v PR #1140.

Neoverené (miestny server nemá rozpoznávanie reči): samotná hlasová odpoveď, míňanie dennej odmeny a balíka, hra spolu s dvoma skutočnými telefónmi. Overí founder v testovacej verzii.

Pri zapnutí treba štyri nastavenia, nie tri: `voice_only_limit`, `voice_only_min_build`, `room_partial_pack_min_build` a `free_monthly_voice_answers` 30 → 100 (bez neho ostáva zadarmo 30 hlasových odpovedí; mení číslo aj vo verzii 1.3, preto až po vydaní novej verzie).

Rozhodnutia foundera 12-05: pred zapnutím to prekliká agent v simulátore proti miestnemu serveru a founder v testovacej verzii z TestFlightu (build na jeho pokyn); prepínače na produkcii po vydaní zapne agent s founderovým povolením; štítok „aktívne“ na karte Plus ostáva skrytý.

## Mimo rozsahu

- Nové platené položky, obmedzenie veľkosti partie, doplnky len pre Plus, zastavenie hry spolu s ponukou.
- App Store obrázky vedené hrou spolu (možno neskôr).
- Nález z #229, že každý nový hráč začína tými istými 50 otázkami: patrí do #229.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#256 — Odlíšenie od AI asistentov: hra spolu, viditeľné overenie, pamäť otázok** (founder 2026-12-03) — hra spolu ide do verejnej verzie, žiadne nové nákupy; staviam: pamäť odohraných otázok na serveri, „Overené · zdroj“ na výsledku, počty overených pri vlastnom balíku; rozhodnuté 12-03: limit len na hlas (100 hlasových odpovedí zadarmo, hra spolu ráta len hlas hostiteľa), balík 100 za 1,99 €, hra spolu verejne hneď, vlastný balík pre partiu ako riadok v Mojich balíkoch → [plán](../issues/issue-256-differentiation-from-assistants.md)
