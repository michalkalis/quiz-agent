# #264 — Kontrola iOS appky: kratšia a bez falošných pádov

**Triage:** enhancement · done
**Status:** 2026-12-15: merania hotové, founder rozhodol (nižšie); krok 1 v PR.
**Zdroj:** founder 2026-12-14/15: „treba skratit tu kontrolu, ale treba premysliet zmeny a upravy… tie co preklikavaju nejake flows su podla mna jedny z najdolezitejsich“.

## Merania (2026-12-15, 35 dlhých behov 9.–14. 12., história 8 týždňov)

- Zelený beh: medián 88–90 min (začiatkom novembra 46). Príprava a kontroly pravidiel 4, zostavenie 7, štart simulátora 7, jednotkové testy 19, obrázky a textové popisy obrazoviek 12, testy klikania (73, „RS“ scenáre) 43.
- 16 padnutých dlhých behov: žiadna chyba v appke. Asi 9 časovanie testov klikania na pomalom stroji, asi 6 zastarané testy alebo obrázky po zámernej zmene.
- 8 týždňov, 145 padnutých behov: testy klikania 59 (26 prešlo na druhý pokus bez zmeny), pixelové obrázky 54, textové popisy 22, jednotkové 10, kontroly pravidiel 13.
- Skutočné záchyty pred zlúčením: jednotkové 4, klikanie 2, textový popis 1, kontroly pravidiel 4, pixely 0.
- Asi 40 % strojového času nazmar (padnuté 26 %, zrušené 9 %, časový limit 4 %).
- Ten istý beh na Macu agenta (M3, zaťažený): zostavenie 2,5 min, jednotkové s obrázkami 9 min, klikanie 22 min. Kontrola súbehu vlákien nespomaľuje (9,0 vs 9,3 min).
- iOS kontrola nie je medzi povinnými kontrolami pravidla vetvy `main`; zlúčenie stráži agent.

## Rozhodnutia foundera (2026-12-15)

1. Kontrola beží na strojoch GitHubu v štyroch súbežných častiach.
2. Po zlúčení do `main` sa neopakuje; plná kontrola pred zlúčením a pred každým buildom do TestFlightu.
3. Padnutý test klikania sa zopakuje, najviac dvakrát („skusme aj 2krat zopakovat“); ak prejde, zlúčenie je povolené a test sa zapíše medzi nestabilné.
4. Pixelové obrázky blokujú ďalej; kontrola pri páde ponúkne nové obrázky na prevzatie, obrázky so systémovým kolieskom načítania idú z porovnania preč.
5. Zrušiť celý zoznam testov, ktoré nič nestrážia (asi 35 preč vrátane štyroch nepoužívaných prvkov, asi 30 zlúčiť alebo premenovať; dva krátke testy klikania zlúčiť do dlhších).

Otvorené (founder 2026-12-15): či repozitár alebo jeho časť skryť. Súkromný repozitár znamená platené stroje GitHubu pre macOS, vtedy treba rozhodnutie 1 prehodnotiť (vlastný Mac).

## Kroky

- [x] **264.1 Rozdelenie kontroly** — štyri časti naraz (jednotkové, obrázky, klikanie A, klikanie B), opakovanie padnutého testu klikania najviac dvakrát s upozornením „Unstable UI test“ pri behu, bez behu po zlúčení do `main`, plná kontrola pred buildom do TestFlightu, bez merania pokrytia (nikto ho nečíta).
- [x] **264.2 Testy klikania odolné** — spoločné „počkaj, kým sa dá ťuknúť, potom ťukni“, animácie vypnuté počas testov, preč pevné čakania a limity 2–3 s; RS-25 čaká na zmenu počítadla otázky, RS-57 overuje zmiznutie bez stopiek; sprísniť RS-02, RS-04, RS-31, RS-55; zlúčiť `testRSPaywall` do RS-19 a `testRSStart` zrušiť.
- [x] **264.3 Obrázky** — obrazovky a prvky s kolieskom načítania von z porovnania pixelov (textový popis ostáva), testy si nastavia jazyk samy, pri páde kontrola nahrá nové obrázky ako jeden balík.
- [x] **264.4 Upratanie jednotkových testov** — zoznam z auditu (rozhodnutie 5).
- [x] **264.5 Najpomalšie jednotkové testy** — 33 testov drží dve tretiny času; tie, čo čakajú na skutočné hodiny, na riadený čas.
- [x] **264.6 Overenie** — tri po sebe idúce zelené behy: časy v časti „Overenie 2026-12-19“.

## Stav po prvom dni (2026-12-16)

Zlúčené: rozdelenie kontroly (PR #1251), opakovanie časti, v ktorej sa nespustil žiadny test (PR #1260), stabilné obrázky (PR #1257), odolnejšie testy klikania (PR #1254), upratanie jednotkových testov (PR #1252), riadený čas v pomalých jednotkových testoch (PR #1258).

Odchýlky od plánu:

- **264.2:** spoločné „počkaj, kým sa dá ťuknúť“ na strojoch GitHubu neobstálo (`isHittable` tam hlási nepravdu aj pri viditeľných prvkoch). Ťuknutie čaká len na existenciu prvku. Preteky s časovačmi appky riešia testovacie prepínače: `--ui-test-quick-note-stays` (RS-57), `--ui-test-room-long-reveal` (RS-52 ťuká na „Ďalej“), `--ui-test-room-long-answer` (RS-28, RS-29). RS-25, RS-28 a RS-44a nechajú výsledok posunúť sa sám.
- **264.3:** na slovenskom simulátore zostáva 121 nezhôd obrázkov: appka formátuje čísla, množné čísla a zoznamy podľa krajiny telefónu (`Locale.current`), nie podľa jazyka appky. Kontrola beží v angličtine, lokálne treba `-testLanguage en -testRegion US`.
- **264.5:** úspora len asi 4 s; čas jednotkovej časti je v počte testov a vykresľovaní, nie v čakaní.

Merania novej kontroly na GitHube (10 behov, 15.–16. 12.):

| Časť | Trvanie |
|---|---|
| Jednotkové | 29–49 min |
| Obrázky | 19–35 min |
| Klikanie A | 26–46 min |
| Klikanie B | 29–49 min |

- Od pridelenia strojov po výsledok najlepšie 50 min; pri viacerých zmenách naraz 2 h a viac. GitHub dáva najviac 5 macOS strojov naraz na účet, jedna zmena zaberie 4.
- Na prvý pokus prešli 3 behy z 10. Šesť behov zasiahol stroj (časť bez stroja, simulátor sa nespustil, pád uprostred), ostatné testy klikania citlivé na pomalý stroj (RS-57, RS-25, RS-28, RS-29, RS-41, RS-53c, RS-34; prvých päť opravených).
- Náš Mac: jednotkové a obrázky 9 min, klikanie 22 min.

## Rozhodnutie 2026-12-16: klikanie na našom Macu, repozitár verejný

Founder: testy klikania bežia na našom Macu, jednotkové testy a obrázky na GitHube; Mac nemá byť kontrolami preťažený. Repozitár ostáva verejný s obmedzeniami. Skrytie len časti by znamenalo prepísať históriu a neskrylo by appku, preto sa nerobí.

Zlúčené v PR #1263 (UI testy na našom Macu, RS-53 a RS-34 bez otázky na ťuknuteľnosť):

- Stroj `mba` (`~/actions-runner`, služba po prihlásení, štítok `trubbo-ui`) spúšťa časť klikania ako jednu úlohu, vždy len jednu naraz. Zostavenie na 4 jadrách, uchované medzi behmi v `~/Library/Caches/trubbo-ci`.
- Klikanie beží na iPhone 17e (iOS 27.0) v angličtine; iPhone 18 Pro ostáva agentom. Počas behu je Mac stlmený.
- Verejný repozitár: nastavenie „schválenie pre všetkých externých prispievateľov“ je zapnuté a nesmie sa uvoľniť, kým je stroj pripojený. Zvyškové riziko: úloha beží pod účtom s prístupom ku kľúčom.
- RS-53 a RS-34 čakajú, kým prvok stojí na mieste, a ťukajú do stredu; otázka na `isHittable` na pomalom simulátore sama zapíše pád.

Prvý beh po zmene (PR #1263): klikanie na Macu 33 min bez opakovaní (prvé zostavenie od nuly), obrázky 33 min, jednotkové 72 min (simulátor GitHubu sa raz nespustil a časť sa zopakovala). Najpomalšia je teraz jednotková časť na GitHube.

264.6 ostáva otvorené, kým nebudú tri behy po sebe zelené: zapísať ich časy sem. Zostáva aj: jednotková časť na GitHube (29–72 min), orezaný text na karte bezplatného plánu na iPhone 17e (kontrola prístupnosti ho toleruje, overiť v appke), urýchlenie kontroly CarPlay.

## Rozhodnutie 2026-12-17: pred buildom do TestFlightu celá kontrola na našom Macu

Founder: pri bežných zmenách ostávajú jednotkové testy a obrázky na GitHube; pred buildom do TestFlightu beží celá kontrola na našom Macu (vstup `own_mac`, release ho zapína sám; ručne: spustiť iOS CI s `own_mac=true`). Zlúčené v PR #1270 (celá kontrola pred buildom na našom Macu, padnutý test klikania sa naozaj opakuje).

- Opakovanie padnutého testu klikania do tejto zmeny nefungovalo nikde: pád v `async` teste s `continueAfterFailure = false` zhodil testovací program a ten test po reštarte preskočil. Triedy s `async` testami preto po páde pokračujú. Nový `async` test klikania: vždy `continueAfterFailure = true`.
- Ťuknutia z poľa úpravy odpovede (potvrdiť, zrušiť úpravu, znova) sa opakujú, kým pole nezmizne: klávesnica vie tlačidlá nadvihnúť (RS-06, RS-08).
- Jednotkové testy nečítajú zoznam jazykov uložený v simulátore.

Časy celej kontroly na Macu (časti idú po sebe): obrázky 5,5–16 min, jednotkové 8–18 min, klikanie 31–41 min; tretia skúška (beh 50050923125) zelená na prvý pokus, spolu 64 min. Tá istá zmena na GitHube: obrázky 30 min, jednotkové 103 min, a prvý pokus oboch častí GitHub zrušil, lebo nepridelil stroj.

## Rozhodnutie 2026-12-18: celá kontrola na našom Macu, rýchla kontrola pred malým buildom

2026-12-17 GitHub pokazil všetky štyri bežné kontroly (nepridelený stroj, zaseknutý testovací program, jednotkové testy 103 min), klikanie na Macu bolo šesťkrát zelené. Founder: keď je Mac zapnutý, nech všetko beží na ňom; hlavný problém je dlhé čakanie na build do TestFlightu, s kontrolami to netreba preháňať; verzie do App Store musia mať všetko zelené.

- Všetky tri časti bežia na `mba`, po jednej (asi 55–65 min). Mac vypnutý: premenná repozitára `IOS_CHECK_ON_GITHUB=true` vráti všetko na GitHub; po zapnutí ju zmazať. (Nahrádza `IOS_UI_ON_GITHUB` a vstup `own_mac`.)
- Build do TestFlightu s malou zmenou: rýchla kontrola, len jednotkové testy (`quick_check`, asi 10–20 min); každá zmena už prešla celou kontrolou pri zlúčení. Väčšie zmeny: celá kontrola. App Store: vždy celá, vstupy na skrátenie sa ignorujú. Úroveň určí founder alebo agent podľa tabuľky v `/testflight`.
- Nové obrázky po zámernej zmene vzhľadu sa vykreslia aj na Macu (sedia s GitHubom na pixel).

## Overenie 2026-12-19 (264.6 hotové)

Tri celé kontroly na Macu po sebe, všetky zelené na prvý pokus (pred úlohou 88–90 min a časté falošné pády):

| Beh | Obrázky | Jednotkové | Klikanie | Spolu práce |
|---|---|---|---|---|
| 50050923125 | 15 | 8 | 40 | 64 min |
| 50387979985 | 15 | 8 | 37 (2 testy prešli až na opakovanie) | 60 min |
| 50416374920 | 15 | 18 | 41 | 74 min |

Rýchla kontrola (len jednotkové testy): 18 min. Jeden jednotkový test čítal schránku Macu a čakal 35 min na povolenie; opravené.

Čo ostáva vedieť: kontroly idú na Macu po jednej, takže pri viacerých zmenách naraz čakajú v rade (posledný beh čakal 39 min). Najdlhšia je časť klikania; ďalšie skrátenie by znamenalo druhý súbežný beh na Macu, teda väčšiu záťaž. Samotné zostavenie buildu do TestFlightu stále beží na GitHube. Drobnosti mimo tejto úlohy: orezaný text na karte bezplatného plánu na iPhone 17e (overiť v appke), urýchlenie kontroly CarPlay, týždenný prehľad nestabilných testov (RS-41 a RS-25 prešli až na opakovanie).

## Nestabilné testy klikania

Test, ktorý prešiel až na opakovanie, zanechá pri behu upozornenie s názvom „Unstable UI test“. Prehľad za posledné behy: `scripts/ios-unstable-ui-tests.sh`. Prejsť raz týždenne a nestabilné opraviť.

## Zvážené a zamietnuté

- Spúšťať len testy dotknuté zmenou: jednotkové testy nie sú usporiadané podľa častí appky (štvrtina sa dá priradiť podľa názvu).
- Uchovávať zostavenie medzi behmi: najviac 5 min, nespoľahlivé.
- Vypnúť kontrolu súbehu vlákien: zmerané, žiadna úspora.
- Menej jazykov v obrázkoch: dlhšie texty sk/cs/uk sú práve tam, kde sa rozloženie láme.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [x] **#264 — Kontrola iOS appky: kratšia a bez falošných pádov** (founder 2026-12-15, hotové 2026-12-19) — celá kontrola beží na našom Macu (60–74 min namiesto 88–90, tri behy po sebe zelené), padnutý test klikania sa opakuje, pred buildom do TestFlightu s malou zmenou len rýchla kontrola (18 min), App Store vždy celá — [plán](../issues/issue-264-ios-check-faster-reliable.md)
