# Skúška: verné vygenerované zvuky

Krok 267.5 v [#267 — zvukové otázky](../../../issues/issue-267-sound-questions.md). Stav 2026-12-30: kredity schválené (strop v pláne #267), zvuky ešte nevznikli: kľúč ElevenLabs nemá povolenie na Sound Effects.

**Otázka skúšky:** znie vygenerovaný zvuk skutočnej veci tak verne, že sa z neho dá odpoveď spoznať? Syntetická siréna v prvej skúške v tomto zlyhala.

## Otázky (návrh, fakty ešte neprešli nezávislým overením)

| # | Otázka | Odpoveď | Čo musí byť počuť |
|---|---|---|---|
| 1 | K čomu sa počítač s týmto zvukom pripájal? | K internetu | vytáčanie, potom piskot a šum starého modemu |
| 2 | Na čo upozorňuje zvonček na tomto stroji? | Blíži sa koniec riadka | klepanie písacieho stroja, potom jedno cinknutie |
| 3 | Čo meria prístroj, ktorý takto praská? | Rádioaktívne žiarenie | nepravidelné suché praskanie, ktoré hustne |
| 4 | Čo sa práve pripravuje v kuchyni? | Pukance | pukanie v hrnci, najprv zriedka, potom husto |
| 5 | Ktorý šport sa tu hrá? | Stolný tenis | rýchle striedanie rakety a stola, ľahká loptička |
| 6 | Ktorý had vydáva tento zvuk? | Štrkáč | súvislé suché hrkanie chvosta |

Podklady: [zvonček](https://patents.google.com/patent/US1873766), [praskanie](https://www.nrc.gov/reading-rm/basic-ref/students/science-101/what-is-a-geiger-counter), [modem](https://www.windytan.com/2012/11/the-sound-of-dialup-pictured.html).

## Zadania pre generátor

1. Vintage 1990s dial-up modem connecting: phone dialing tones, then screeching handshake and hiss, close recording, no voice
2. Old mechanical typewriter typing steadily, then a single small bell ding, close recording, no voice
3. Geiger counter clicking, dry irregular clicks, slow at first and then much denser, no voice, no beeps
4. Popcorn popping in a covered pot on a stove, sparse pops becoming rapid, no voice
5. Table tennis rally, light ball alternating between paddle and table, quick rhythm, indoor hall, no voice
6. Rattlesnake rattling its tail, continuous dry buzz, close recording outdoors, no hiss, no voice

## Postup

- ElevenLabs Sound Effects, tri pokusy na zvuk, 8 sekúnd: 18 zvukov, spolu 2,4 minúty. Podľa cenníka 0,12 USD za minútu, teda asi 0,30 USD; v kreditoch najviac asi 5 800 (40 za sekundu).
- Generovanie zvuku od OpenAI, z ktorého nápad vyšiel, je podľa dostupných zdrojov len v ChatGPT a Codexe, nie cez API.
- Z troch pokusov sa vyberie jeden a founder ho vypočuje bez odpovede: spoznal, neistý, nespoznal, a či ho otázka baví.
- Úspech: aspoň 4 zo 6 spozná a aspoň 3 ho bavia. Inak ostávame pri voľných nahrávkach a vlastných melódiách.

## Pred zaradením do hry

- [Podmienky ElevenLabs](https://elevenlabs.io/sound-effects-terms) (18. 12. 2026) dovoľujú zvuky v aplikáciách len spojené s iným materiálom a zakazujú ponúkať ich ako „isolated audio files“. Zvuk spojený s prečítanou otázkou je bezpečnejší výklad, samostatné tlačidlo „Prehraj zvuk“ je riziko. Treba písomný súhlas alebo iný spôsob prehrávania.
- Nezávislé overenie faktov a preklady ako pri ostatných zvukových otázkach. Vygenerované zviera nie je dôkaz, ako znie skutočné: pri zvieratách má prednosť voľná nahrávka.
