# #264 — Kontrola iOS appky: kratšia a bez falošných pádov

**Triage:** enhancement · in-progress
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

- [ ] **264.1 Rozdelenie kontroly** — štyri časti naraz (jednotkové, obrázky, klikanie A, klikanie B), opakovanie padnutého testu klikania najviac dvakrát s upozornením „Unstable UI test“ pri behu, bez behu po zlúčení do `main`, plná kontrola pred buildom do TestFlightu, bez merania pokrytia (nikto ho nečíta).
- [ ] **264.2 Testy klikania odolné** — spoločné „počkaj, kým sa dá ťuknúť, potom ťukni“, animácie vypnuté počas testov, preč pevné čakania a limity 2–3 s; RS-25 čaká na zmenu počítadla otázky, RS-57 overuje zmiznutie bez stopiek; sprísniť RS-02, RS-04, RS-31, RS-55; zlúčiť `testRSPaywall` do RS-19 a `testRSStart` zrušiť.
- [ ] **264.3 Obrázky** — obrazovky a prvky s kolieskom načítania von z porovnania pixelov (textový popis ostáva), testy si nastavia jazyk samy, pri páde kontrola nahrá nové obrázky ako jeden balík.
- [ ] **264.4 Upratanie jednotkových testov** — zoznam z auditu (rozhodnutie 5).
- [ ] **264.5 Najpomalšie jednotkové testy** — 33 testov drží dve tretiny času; tie, čo čakajú na skutočné hodiny, na riadený čas.
- [ ] **264.6 Overenie** — tri po sebe idúce zelené behy, zapísať časy sem.

## Nestabilné testy klikania

Test, ktorý prešiel až na opakovanie, zanechá pri behu upozornenie s názvom „Unstable UI test“. Prehľad za posledné behy: `scripts/ios-unstable-ui-tests.sh`. Prejsť raz týždenne a nestabilné opraviť.

## Zvážené a zamietnuté

- Spúšťať len testy dotknuté zmenou: jednotkové testy nie sú usporiadané podľa častí appky (štvrtina sa dá priradiť podľa názvu).
- Uchovávať zostavenie medzi behmi: najviac 5 min, nespoľahlivé.
- Vypnúť kontrolu súbehu vlákien: zmerané, žiadna úspora.
- Menej jazykov v obrázkoch: dlhšie texty sk/cs/uk sú práve tam, kde sa rozloženie láme.
