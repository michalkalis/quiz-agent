# #236 — Rodinná sekcia „S deťmi“

**Triage:** enhancement · done
**Status:** 2026-12-25: sekcia je zapnutá aj pre hráčov z App Store od 2026-12-20; oprava znenia zadržaných detských otázok ide v #265 (verzia 1.4). Predošlé označenie: enhancement · ready-for-agent · Staršie: 2026-11-18: 236.1 hotové a naživo vrátane doladení z druhej skúšky (šírka tém PR #830, limit tém PR #837, jazyková oprava PR #836/#840, rovnaký fakt PR #843); 236.3 smer vybratý (B, režim na Úvode); ďalej izolácia otázok s pásmom na serveri, nižší vejár na Úvode, potom pilot obsahu a sekcia v appke
**Founder:** 2026-11-15 „do kvízu by sa veľmi hodila trochu viac separátna sekcia pre deti … ide skôr o to, aby rodičia mohli hrať s deťmi. Hlavne mať detské témy, možno deliť podľa veku.“

## Prečo

Rodiny s deťmi sú od MVP prvý smer rastu, ale dnes pre ne v appke nie je nič:

- Detská kategória zanikla pri prechode na záujmové kategórie (2026-08-26). 52 otázok je v archíve, nehrá sa žiadna.
- Pole vhodnosti podľa veku na otázke (`age_appropriate`: all / 8+ / 12+ / 16+) existuje v modeli, generátore aj nastaveniach appky, ale pri výbere otázok sa nepoužíva.
- Formulár vlastného balíka radí zadať „vesmír pre deti“, ale balík sa generuje postupom pre dospelých: produkcia beží v priamom režime (`question_generation_direct.md`, „broad international adult audience“), detská šablóna je napojená len na režim so zdrojovými faktami a na zrušenú kategóriu `kids`, navyše je písaná pre 8–14 rokov.

## Rozhodnutia foundera (2026-11-15)

| Otázka | Voľba |
|---|---|
| Čím začať | Najprv vek pri vlastnom balíku, potom sekcia „S deťmi“ |
| Vekové pásma | **4–6, 7–9, 10–12** hneď od začiatku |
| Otázky „na pokec“ (absurdné, bez správnej odpovede, bez bodov) | **Áno, už v prvej verzii**; 2026-11-18 zmenené na „zatiaľ nie“ (236.6 odložené) |

Skoršie: hádanky „čo som“ founder odmietol ako detinské klišé (2026-10-14), nepoužívať.

2026-11-18 (k plánu stavby 236.5): kolo s deťmi sa počíta do limitu zadarmo, rozohrané kolo sa vždy dohrá, ponuka len na Úvode; hraničné otázky hodnotí founder naslepo, čisté idú automaticky; vydať všade hneď s vetou, že odpovedá dospelý; kolo 6 otázok pre 4–6, inak 10; „na pokec“ zatiaľ nie; zahraná téma sa opakuje od najstarších („Už ste hrali, opakujeme“); skutočné názvy značiek bez log. Podrobne v [pláne stavby](issue-236-family-mode-build.md).

## Mantinely (Apple a súkromie)

Overené z App Store Review Guidelines 1.3, 2.3.8, 5.1.4:

- **Do Kids Category nevstupujeme.** Je dobrovoľná; zakazuje posielať hlas a údaje o zariadení tretím stranám, analytiku tretích strán, odkazy a nákupy mimo rodičovskej brány. S hlasom v cloude, Sentry, nákupmi a odkazmi na zdroje otázok je nesplniteľná, a kto raz vstúpi, musí pravidlá plniť natrvalo.
- **Mimo nej platí zákaz slov:** názov, podnadpis, ikona, snímky ani popis nesmú naznačovať, že hlavným publikom sú deti; „For Kids / For Children“ je vyhradené pre Kids Category. Kľúčové slová pravidlo nemenuje, berieme ich rovnako opatrne.
- **Sekcia s detskými témami vo vnútri appky zakázaná nie je.** Rámovanie: rodinné, „hraj s deťmi“, hráč a majiteľ účtu je rodič. Toto je náš výklad, Apple ho nikde výslovne nepotvrdzuje a overený precedens sa nenašiel.

Pravidlá návrhu, ktoré z toho plynú:

1. Žiadne detské účty ani profily. Vek je nastavenie obsahu („otázky pre 7–9“), nikdy údaj o osobe, a neposiela sa do analytiky ako vlastnosť hráča.
2. Nákupy a prihlásenie ostávajú v častiach pre rodiča; v sekcii žiadne výzvy na nákup počas hry.
3. V detských otázkach sa neotvára web so zdrojom (zdroj sa ukladá ďalej, len sa neponúka odkaz).
4. Texty v App Store a na webe: „rodinné“, „hraj s deťmi“, nie „pre deti“ ani „detský kvíz“.

## Riešenie

### 236.1 Vek pri vlastnom balíku

- Objednávka dostane nepovinnú voľbu „Pre koho“: dospelí (predvolené) / deti 4–6 / 7–9 / 10–12. Nepovinné pole, staré buildy fungujú bez zmeny.
- **Šablóna:** nový detský variant šablóny priameho režimu (tá istá cesta ako dnešná produkcia, žiadne prepínanie režimu generovania, teda rovnaká cena a overovanie; priamy režim dnes skladá zadanie raz na generátor, voľbu šablóny podľa objednávky treba doplniť). Pravidlá: bez násilia, alkoholu, romantiky, hororu, politiky; krátke vety, jednoduché slová. Stará šablóna pre 8–14 ostáva len ako podklad.
- **Pásmo a obtiažnosť sú dve osi:** pásmo určuje slovník, dĺžku a tvar otázky; obtiažnosť (ľahká / stredná / ťažká) znamená „v rámci pásma“. Šablóna nesmie vek odvodzovať z obtiažnosti.
- **Kontrola po vygenerovaní na serveri** (nález externej revízie 2026-08-09: nie len pokyn v zadaní): pevné limity dĺžky podľa pásma + malý model ako sudca zakázaných okruhov. Zoznam slov sme zavrhli, v štyroch skloňovaných jazykoch je krehký. Pri detskom balíku platí opak než inde: keď kontrola zlyhá alebo si nie je istá, otázka vypadne. Výpadok samotného sudcu sa neberie ako zamietnutie otázok: kontrola sa zopakuje a ak nejde ani potom, objednávka sa zastaví ako zlyhaná (bežná cesta vrátenia), aby dopĺňanie nekupovalo ďalšie behy v rámci rozpočtu objednávky zbytočne.
- Kontrola témy pred platbou (#233 — kontrola témy vlastného balíka) dostane detský stupeň (hraničná téma sa zastaví, nezjemňuje sa). Je to len pohodlie pre hráča: volá ju appka a pri chybe pustí, takže skutočnou poistkou sú šablóna a kontrola po vygenerovaní.
- Znovupoužitie hotových balíkov (#225 — hotové balíky znova) berie vek ako súčasť zhody, detský a dospelý balík na tú istú tému sa nezamieňajú.
- **Prvá skúška (2026-11-15, 3×4 otázky, 3,61 USD) a verdikt foundera:** „trochu nudné pre deti“. Zabralo „Ráno po prebudení si o kúsok vyšší než večer“ (vlastné telo a život dieťaťa), nezabral učebnicový fakt o Venuši. Zábavnosť pre dospelého nie je zábavnosť pre dieťa, ani pre inak staré dieťa. Preto PR #807: sudcovia kvality aj kontrola „bežného hráča“ hodnotia ako dieťa daného pásma, áno/nie otázky bez stropu pre 4–6 a 9 z 30 pre staršie (dospelí 2 z 30), odpoveď do 6 slov pre 7–9 a 10–12 (4–6 ostáva 2), zadanie vedie k vlastnému telu, domovu, jedlu a veciam, čo sa dajú hneď vyskúšať; neškodný telesný humor je povolený. Zadania pre dospelých sa nezmenili (strážené odtlačkom v testoch).
- **Druhá skúška (2026-11-17; „fuj, ale pravda“ 4–6, LEGO 7–9, Harry Potter cez skutočný svet 10–12) a verdikt foundera:** „vcelku sú zábavné“. Výhrada: deti nemajú predstavu o vysokých číslach, takže tipovanie rádovo veľkých čísel nie je otázka pre ne; menšie počty sú v poriadku. Preto PR #818 (naživo): odpoveď ani možnosť nesmie niesť číslo nad 10 (4–6), 100 (7–9), 1 000 (10–12), founder hranice potvrdil; číslo vo vysvetlení ostať môže. Vedľajší účinok: vypadne aj rok ako odpoveď.
- Otvorené z druhej skúšky: úzke zadanie skĺzne k jednej podtéme (Harry Potter: tri zo štyroch otázok o sovách); kontrola textu nezachytila nejednotné meno (Hedwiga / Hedviga) a čiarku navyše; skúšobný beh nevie čerpať kredit z predplatného (chýba zmiešaná cesta Claude priamo, ostatné cez OpenRouter).
- Zvolené pásmo si formulár pamätá do ďalšej objednávky (founder 2026-11-15).
- Otvorené: tvar otázky pre 4–6 je len pokyn v zadaní, nie pevná kontrola; overovač faktov môže zjednodušenú detskú odpoveď označiť ako nepresnú. Sledovať v druhej skúške.
- Hotovo keď: skutočný balík „vesmír“ pre 7–9 prejde detskou šablónou aj kontrolou a founder ho posúdi; analytická udalosť objednávky nesie pásmo.

### 236.2 Texty a súlad

- App Store kľúčové slová a plán vlastnej stránky „Rodina a deti“ (#220 — App Store marketing) prepísať na rodinné rámovanie; `kids quiz` vypustiť.
- Zásady súkromia: doplniť hlas dieťaťa pri hre s rodičom (appka je určená dospelým, hlas sa po prepise neukladá).
- Znova prejsť dotazník vekového hodnotenia; overiť vek digitálneho súhlasu v SR a ČR (predpoklad 16 a 15, neoverené).
- **Otvorené, treba právnika pred vydaním sekcie v USA:** americký COPPA posudzuje aj časť služby zameranú na deti a výnimka pre hlasové nahrávky nerieši posielanie zvuku službe na prepis. Rámovanie „hráčom je rodič“ pokrýva pravidlá Apple o slovách, nie nutne toto. Founder 2026-11-18: vydať všade s vetou, že odpovedá dospelý; riziko prijal. Právnik je nepovinný ďalší krok, nie podmienka vydania.

### 236.3 Návrh obrazoviek

Plátno: https://claude.ai/artifact/RaPirQB58rKk4qws7Pjsos (smery A/B/C, rad „V hre“, sekcia „B · rozpracované“).

Rozhodnutia foundera 2026-11-18:
- **Smer B, režim na Úvode:** prepínač „Kvíz | S deťmi“ hore na Úvode zmení Úvod na rodinnú verziu; balíček ukazuje témy a namiesto náročnosti je vek. Žiadna nová záložka.
- **Appka si režim pamätá** aj po zavretí (proti môjmu odporúčaniu otvárať vždy v bežnom kvíze). Zapnutý režim preto musí byť na Úvode zreteľný: prepínač a tlačidlo „Štart s deťmi“.
- **Nižší vejár kategórií** na Úvode v oboch režimoch (karty asi o 30 % menšie, výška z ~300 na ~200 bodov); pás kariet zamietnutý. Ide von samostatne ako zmena Úvodu.
- **Témy podľa pásma**, kolo vždy na jednu tému. Návrh rozdelenia: 4–6 Tvoje telo; Fuj, ale pravda; Veci doma; Superschopnosti zvierat; Dinosaury; Zvuky a smiešne slová. 7–9 Tvoje telo; Fuj, ale pravda; Jedlo ako veda; Ako sa čo vyrába; Superschopnosti zvierat; LEGO; Minecraft; Rekordy; Dinosaury. 10–12 Jedlo ako veda; Dalo by sa to?; Rekordy; Harry Potter; Minecraft; Vesmír; Špióni a šifry.
- V hre: bez časového limitu; po zlej odpovedi len správna odpoveď a „Prečo“; 4–6 dve veľké tlačidlá; „na pokec“ na vlastnej karte s tlačidlom „Ďalšia“ (odložené 2026-11-18); koniec kola „Toto ste sa dozvedeli“ bez skóre. Prvé prepnutie otvorí voľbu veku, potom sa vek mení v stĺpci „Vek“.

### 236.4 Obsah

- **Pilot 2026-11-18 (20 otázok, 4 balíky) a verdikt foundera:** 10–12 Špióni a šifry „super“; 7–9 Ako sa čo vyrába „vcelku ok“; 7–9 Jedlo ako veda „ok, ale trochu nudné“; 4–6 Tvoje telo „príliš očividné a príliš detsky napísané“, vysvetlenie „prečo“ sa mu páči. Z toho: (1) všeobecné témy majú byť v ponuke v menšine, viac ťahajú aktuálne záľuby a hry (Minecraft, LEGO, Roblox, Pokémon, futbal); founder si tým nie je istý, overiť na skutočných rodičoch; (2) pre 4–6 sa nepýtať na to, čo dieťa určite vie, radšej na prekvapivý dôvod ako výber z dvoch, a písať obyčajnými slovami bez zdrobnenín (v zadaní od tejto zmeny); (3) otázka zaujímavá aj pre dospelého nevadí, pásmo ju drží mimo bežného kvízu.
- Founder 2026-11-17 schválil celý zoznam 30 tém z rešerše (telo a zmysly, fuj ale pravda, jedlo ako veda, veci doma, ako sa čo vyrába, značky a hry cez skutočný svet, rekordy, „dalo by sa to?“, peniaze, špióni, optické klamy, superschopnosti zvierat, dinosaury, vesmír cez dieťa, zvuky a smiešne slová).
- Lákavé témy podľa foundera (2026-11-15): menej bežné a zo života dieťaťa, napríklad Harry Potter, LEGO, jedlo, veci z každého dňa, čo niečo naučia; „fuj, ale pravda“ o tele pre najmenších. Známe značky a príbehy cez skutočný svet okolo nich (ako vzniká kocka, kde sa nakrúcalo), nie cez dej.
- Témy na štart: zvieratá, rozprávky a večerníčky, vesmír, ľudské telo, príroda, šport, jedlo, Slovensko a Česko. Miestne témy natívne v sk/cs, ostatné podľa bežného postupu korpusu.
- Pásmo sa ukladá ako samostatný údaj otázky (dnešné 8+/12+/16+ hovorí „od koľkých rokov je to vhodné“, nie „pre koho je to písané“); jedna otázka patrí jednému pásmu.
- **Izolácia od bežného kvízu:** spoločný filter výberu otázok (`_build_metadata_filters`, vetva spoločnej knižnice: bežná hra a denná výzva) predvolene vynechá všetko, čo má pásmo. Hra kúpeného balíka sa nemení, tá je oddelená už svojím balíkom, takže detský balík z 236.1 sa prehrá celý aj v starých buildoch. Otázky s pásmom dostane len hra, ktorá si pásmo výslovne vyžiada. Staré buildy a bežní hráči tak detskú otázku nedostanú nikdy; kvalita dnešného kvízu sa nemení. Filter ide do produkcie skôr než prvá otázka s pásmom.
- Pilot ~20 otázok na pásmo, founder skalibruje rubriku pre deti, až potom plný beh (~150 na pásmo a jazyk). Odhad nákladov pred behom na schválenie.
- 52 archivovaných otázok prejsť novou rubrikou, použiteľné vrátiť.

### 236.5 Sekcia v appke

Výber otázok podľa pásma a témy, obrazovky podľa 236.3, analytické udalosti (vstup do sekcie, pásmo, téma, dohraté kolo), za vypínačom na serveri.
Plán stavby (API, appka, kroky, otázky pre foundera): [issue-236-family-mode-build.md](issue-236-family-mode-build.md).

### 236.6 Otázky „na pokec“

Odložené, founder 2026-11-18 („tie na pokec by som zatiaľ celkovo nedával. to asi nepotrebujeme“). Pôvodný návrh (samostatný údaj „hodnotí sa“, podávanie len buildom, ktoré ich vie zahrať) je v histórii tohto súboru.

### 236.7 Pásmo 4–6

Len otázky áno/nie alebo výber z dvoch, odpoveď môže ťuknúť rodič. Pred vydaním skúška rozpoznávania hlasu so skutočnými deťmi v sk/cs (rodič súhlasí, nič sa neukladá); ak hlas nestačí, pásmo ide von len s ťukaním.

### Neskôr

Hra spolu s pásmom pri hráčovi (dieťa dostane na tú istú tému ľahšiu otázku, tím rodič + dieťa) — až podľa používania sekcie.

Otázky „na pokec“ (236.6), ak sa k nim founder vráti.

## Riziká

| Riziko | Ošetrenie |
|---|---|
| App Review vyhodnotí appku ako určenú deťom | Rámovanie na rodiča, žiadne detské motívy v ikone a snímkach, sekcia za vypínačom na serveri |
| Hlas malých detí sa nerozpozná (štúdie: až tretina slov zle u škôlkarov; sk/cs nemerané) | 236.7: uzavreté odpovede, ťuknutie rodiča, skúška pred vydaním |
| Nevhodná otázka v detskom obsahu | Kontrola po generovaní (pevné limity dĺžky + malý model ako sudca, pri neistote otázka vypadne) + overovanie faktov ako dnes |
| COPPA v USA (nejasné, viď 236.2) | Founder riziko prijal (2026-11-18), veta „odpovedá dospelý“ nie je právna záruka; vypínač podľa krajiny ako páka; právnik nepovinne |
| Dopyt je neoverený (žiadne dáta o hľadanosti ani tržbách) | 236.1 je malý krok a zmeria záujem cez podiel detských objednávok |

## Zdroje

- App Store Review Guidelines 1.3, 2.3.8, 5.1.4: https://developer.apple.com/app-store/review/guidelines/ · https://developer.apple.com/app-store/kids-apps/
- Vekové hodnotenia: https://developer.apple.com/help/app-store-connect/reference/age-ratings
- COPPA: https://www.ftc.gov/business-guidance/resources/complying-coppa-frequently-asked-questions
- Rozpoznávanie detskej reči: https://the-learning-agency.com/guides-resources/closing-the-child-speech-recognition-gap-evidence-limitations-and-paths-forward/ · https://www.cise.ufl.edu/~esmaeili/assets/speech-paper.pdf
- Vekové pásma u iných: https://weekend.com/post/trivia-questions-for-kids · https://quizado.com/blog/trivia-questions-for-kids
- Interné: `docs/research/competitive-analysis-voice-driving-trivia-2026-06-27.md` (rodinný klin), `docs/issues/issue-162-kids-prompt-wiring.md`, `docs/issues/issue-170-question-dedup-coverage-steering.md` (vek ako samostatná os)

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#236 — Rodinná sekcia „S deťmi“** (founder 2026-11-15) — rodičia hrajú s deťmi: detské témy v troch pásmach (4–6, 7–9, 10–12) a otázky „na pokec“ bez správnej odpovede; do detskej kategórie App Store nejdeme, texty len „rodinné“; 236.1 hotové: server (PR #803), formulár appky (PR #806), kontroly očami dieťaťa (PR #807); 236.1 naživo vrátane doladení; 236.3 smer B vybratý 11-18 (režim na Úvode, nižší vejár, témy podľa pásma); server S1/S2 a appka A1 (Úvod, PR #879) zlúčené; A2 v PR: kolo ide cez dnešné obrazovky hry (founder 11-18); 12-02 pásmo 4–6 dostáva aj otázky s 3–4 možnosťami a krátke otvorené, pilot 4–6 ohodnotený a vložený do produkcie (12-04), pilot 7–9 a 10–12 ohodnotený a vložený (12-08, 11 schválených, 32 len pre betu); režim zapnutý pre betu 12-08, App Store vypnutý — [plán](../issues/issue-236-family-section.md), [plán stavby](../issues/issue-236-family-mode-build.md)
