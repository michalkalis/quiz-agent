# #262 — Samostatné testovanie hlasu z nahrávok bety

**Triage:** enhancement · ready-for-agent
**Status:** 2026-12-25: koniec nahrávania sa už skúša na reálnych nahrávkach. Ďalej viac údajov k nahrávke, povely, označovanie a pravidelný beh pred vydaním. Predošlé označenie: enhancement · in-progress
**Zdroj:** founder 2026-12-13: „je potrebné, aby si vedel mega sám testovať. Brať nahrávky z beta appky a používať pri testovaní a zvyšovaní kvality rozpoznávania odpovedí.“ Nadväzuje na #197 — vzorky hlasu z bety.

## Čo už existuje (overené 2026-12-13)

- **Zber:** beta (nie App Store) po súhlase testera ukladá nahrávku odpovede a údaje k nej (jazyk, zvuková cesta, otázka, správna odpoveď, prepis, rozhodnutie appky, začiatok a koniec reči) do súkromného úložiska. Uchovanie najviac 12 mesiacov, výmaz na žiadosť funguje; automatické mazanie po 12 mesiacoch ešte neexistuje (197.8).
- **Lokálna kópia mimo repozitára:** asi 252 nahrávok (226 sk, 15 cs, 11 en), 79 ručne označených founderom.
- **Prehranie rozpoznania odpovede:** `scripts/voice_replay.py` pustí nahrávky cez rozpoznanie reči, rozbor odpovede a hodnotenie tak, ako to robí server, a porovná s označením.
- **Prehranie ukončenia nahrávania:** testy v appke poháňajú skutočnú logiku ukončenia, zatiaľ len syntetickou rečou a šumom.
- **Dáta z prevádzky:** udalosť o každej nahranej odpovedi (dôvod ukončenia, detektor, oneskorenie konca, cesta zvuku).

## Čo chýba

1. Ukončenie nahrávania sa neskúša na reálnych nahrávkach.
2. Hlasové povely („znova“, „ďalšia“…) sa nenahrávajú vôbec, skúšajú sa len na texte.
3. K nahrávke chýba, čo hráč nakoniec spravil (potvrdil, opravil, nahral znova), dôvod ukončenia a detektor.
4. Označenia sú len v lokálnych súboroch; server ich nevie uložiť.
5. Vzorka je malá a jednostranná: väčšinou jeden hlas, slovenčina.
6. Nič z toho nebeží pravidelne ako poistka pred vydaním.

## Zásady

- Repozitár je verejný: nahrávky, prepisy ani riadky po jednej nahrávke doň nejdú, len súhrnné čísla. Prehrávanie beží na tomto Macu alebo v súkromnom úložisku, nie na verejných CI strojoch.
- Zber ostáva len v bete a len so súhlasom.

## Kroky

1. **Ukončenie nahrávania na reálnych nahrávkach** (PR `test/262-real-recording-replay`): voliteľný lokálny test prehrá všetky nahrávky cez starú a novú logiku aj neurónový detektor; výstup: ako často a kedy skončí, koľko odpovedí by useklo.
2. **Viac údajov k nahrávke v bete:** čo hráč spravil na potvrdení, dôvod ukončenia, detektor, cesta zvuku, krátky chvost po zastavení (aby sa dal skúšať aj neskorší koniec).
3. **Nahrávky povelov v bete** (so súhlasom, rovnaké úložisko): okno počúvania povelu a čo appka rozpoznala; prehranie cez rozpoznávač povelov na Macu.
4. **Označovanie:** uloženie označenia na server a jednoduchá stránka na označovanie; agent predoznačí, founder alebo tester potvrdí sporné.
5. **Pravidelný beh pred vydaním:** jeden príkaz prehrá celú sadu (ukončenie, povely, rozpoznanie odpovede) a porovná s minulým behom; zhoršenie zastaví vydanie.
6. **Širšia vzorka:** viac testerov a jazykov (cs, en, uk), nahrávky z auta.

## Otvorené

- Krok 3 mení, čo beta nahráva (aj povely, nielen odpovede): text súhlasu a zásady súkromia treba doplniť; rozhoduje founder.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#262 — Samostatné testovanie hlasu z nahrávok bety** (founder 2026-12-13) — agent prehráva reálne nahrávky z bety cez ukončenie nahrávania, povely a rozpoznanie odpovede bez človeka pri telefóne; krok 1 (ukončenie nahrávania na reálnych nahrávkach) v práci — [plán](../issues/issue-262-voice-self-testing.md)
