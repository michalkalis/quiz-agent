# Kids questions trial 2026-12-20 (not imported)

#236 — family section „S deťmi“. A small Slovak trial before any big kids batch: 36 new questions, 6 per topic
(4–6 Dinosaury, Fuj ale pravda · 7–9 LEGO, Minecraft · 10–12 Harry Potter, Špióni a šifry). **Nothing imported, no
production writes.** The only production access was a read-only dump of the existing sk kids questions for the duplicate check.

## Result

| | count |
|---|---|
| written | 36 (per topic: 4–6 two-option 2 + multiple choice 2 + open 2; 7–9 and 10–12 multiple choice 2 + open 4) · 19 easy, 16 medium, 1 hard |
| kids length caps (`app.kids_check.length_violation`) | 36 / 36 within |
| gates-v2 pass (source quality, sk language gate on Opus, whole-question fact-check on Opus) | **32 / 36** |
| held: language | 3 (gross-06, lego-02, spy-02: one unnatural phrase each) |
| held: fact-check | 1 (mc-02: explanation adds "even on the player's shoulder", not supported) |
| paid spend | 0 (paid sample 0, spend counter refuses every reservation, paid keys blanked) |

Note hp-06: its source (open.edu) could not be fetched; it passed by the documented rule (every claim supported,
replacement source proposed: hp-lexicon.org, a fan site). Check before any import.
Held rows stop at the first failed gate, so the three language holds were not fact-checked.

## How it was made

- Same route as the 12-02 and 12-06 pilots: Opus on the Claude subscription writes natively in Slovak, checks each fact
  on a web page and copies the excerpt word for word. One writer per band, drafting ~10 candidates per topic and keeping 6.
- Writer brief = the generator's kids prompt (`prompts/question_generation_direct_kids.md`, unchanged) with its band
  section from `app.audience`, plus the trial's `brief.json` (theme, shapes, **rule**) and the avoid list of all 80 sk
  kids questions in production (`live-sk-kids.json`). The rule is the children's counterpart of the adult rule in
  `topup-trends-2026-12-17/themes-fun1.json` (founder 2026-12-18: facts the player can know or guess, answer delights,
  no record-keeping facts, about half easy, direct and short, one-sentence explanation within the source, Slovak case
  of answers and options, no Harry Potter spoilers). No generator code or prompt changed.

## Files

`brief.json` (rule per topic) · `prompt.py` → `writer-prompt-<band>.txt` · `gen/<band>.json` (writers) · `merge.py` →
`questions.json` (pilot import format) · `gates.sh` / `gates.py` → `gates.json` (per-row verdicts and evidence) ·
`dump_live.sh` / `dump_live.py` → `live-sk-kids.json` (read-only).

## Questions

| id | band | level | question | answer (options) | gate |
|---|---|---|---|---|---|
| dino-01 | 4–6 | easy | Keď dinosaurovi vypadol zub, narástol mu nový? | Áno (Áno / Nie) | pass |
| dino-02 | 4–6 | easy | Sedeli niektoré dinosaury na vajciach v hniezde? | Áno (Áno / Nie) | pass |
| dino-03 | 4–6 | medium | Ktoré zviera je dinosaurus, ktorý žije aj dnes? | Sliepka (Mačka / Sliepka / Žaba) | pass |
| dino-04 | 4–6 | easy | Ktorému zvieraťu sa podobal brachiosaurus s dlhým krkom? | Žirafe (Krokodílovi / Slonovi / Žirafe) | pass |
| dino-05 | 4–6 | easy | Po koľkých nohách chodil tyranosaurus? | Po dvoch | pass |
| dino-06 | 4–6 | medium | Koľko krídel mal malý dinosaurus mikroraptor? | Štyri | pass |
| gross-01 | 4–6 | easy | Vyčistí si žirafa nos jazykom? | Áno (Áno / Nie) | pass |
| gross-02 | 4–6 | medium | Je biela časť vtáčieho kakania vlastne cikanie? | Áno (Áno / Nie) | pass |
| gross-03 | 4–6 | easy | Prečo sa prasa váľa v blate? | Chladí sa (Je hladné / Chladí sa / Chce spať) | pass |
| gross-04 | 4–6 | medium | Z čoho je veľa prachu u vás doma? | Z kože (Z cukru / Z kože / Z múky) | pass |
| gross-05 | 4–6 | easy | Čo mačka niekedy vyvráti, lebo sa umýva jazykom? | Chlpy | pass |
| gross-06 | 4–6 | medium | Čím si mucha zmäkčí tvrdé jedlo, kým ho vysaje? | Slinami | hold: language_fail |
| lego-01 | 7–9 | easy | Čo má kocka LEGO zospodu, aby pevne držala na iných kockách? | Trubičky (Magnety / Lepidlo / Trubičky / Pružinky) | pass |
| lego-02 | 7–9 | medium | Plast na kocky LEGO v továrni zohrejú, kým nezmäkne. Na čo sa vtedy podobá? | Na cesto (Na vodu / Na cesto / Na piesok / Na sklo) | hold: language_fail |
| lego-03 | 7–9 | easy | Prečo majú postavičky LEGO namiesto dlaní malé štipce? | Aby mohli držať veci | pass |
| lego-04 | 7–9 | medium | Na čo sa podobá budova LEGO House v dánskom Billunde? | Na kopu kociek LEGO | pass |
| lego-05 | 7–9 | medium | Čím je povolaním Emmet, hrdina filmu LEGO príbeh? | Stavebným robotníkom | pass |
| lego-06 | 7–9 | easy | Čo ovláda červený nindža Kai z LEGO Ninjago? | Oheň | pass |
| mc-01 | 7–9 | easy | Čím musíš v Minecrafte kŕmiť vlka, aby sa skrotil a bol tvoj? | Kosťami | pass |
| mc-02 | 7–9 | easy | Čo robia papagáje v Minecrafte, keď blízko nich hrá hudba z jukeboxu? | Tancujú (Spievajú / Tancujú / Zaspia / Odletia) | hold: factcheck_fail |
| mc-03 | 7–9 | easy | Čím platíš osadníkom, keď s nimi v Minecrafte obchoduješ? | Smaragdmi | pass |
| mc-04 | 7–9 | medium | Čo niekedy vypadne z malej pandy v Minecrafte, keď kýchne? | Sliz | pass |
| mc-05 | 7–9 | medium | Čo dostaneš, keď hubovú kravu mooshroom podojíš do misky? | Hubovú polievku (Mlieko / Hubovú polievku / Med / Kakao) | pass |
| mc-06 | 7–9 | hard | Čo sa v Minecrafte stane so zvieraťom, keď mu menovkou dáš meno Dinnerbone? | Otočí sa hore nohami | pass |
| hp-01 | 10–12 | easy | Aký tvar má jazva na Harryho čele? | Blesk | pass |
| hp-02 | 10–12 | easy | Akú farbu vlasov má Ron a celá jeho rodina Weasleyovcov? | Ryšavú | pass |
| hp-03 | 10–12 | easy | Podľa metlobalu vznikol skutočný šport, v ktorom ľudia behajú po zemi. Čo musí mať každý hráč medzi nohami? | Palicu | pass |
| hp-04 | 10–12 | medium | Na niektorých schodiskách na Rokforte si treba dávať pozor na zradný schod. Čo taký schod urobí? | Zmizne | pass |
| hp-05 | 10–12 | medium | Meno Dumbledore je staré nárečové anglické slovo. Čo znamená? | Čmeliak (Mravec / Čmeliak / Ježko / Lienka) | pass |
| hp-06 | 10–12 | medium | Rokfort má v erbe latinské heslo. Čo ti radí nikdy nerobiť spiacemu drakovi? | Štekliť ho (Kŕmiť ho / Česať ho / Štekliť ho / Hladkať ho) | pass |
| spy-01 | 10–12 | easy | Neviditeľným fixom napíšeš tajnú správu. Akým svetlom na ňu posvietiš, aby sa objavila? | Ultrafialovým | pass |
| spy-02 | 10–12 | easy | Ako vyťukáš tiesňový signál SOS v Morseovej abecede? | Tri bodky, tri čiarky, tri bodky | hold: language_fail |
| spy-03 | 10–12 | easy | Šifra, v ktorej posunieš každé písmeno v abecede o pár miest, nesie meno slávneho Rimana. Ktorého? | Caesara | pass |
| spy-04 | 10–12 | medium | Chlapec, ktorý roznášal noviny, dostal ako platbu podozrivo ľahkú mincu. Keď mu spadla, otvorila sa. Čo bolo vnútri? | Mikrofilm s číslami | pass |
| spy-05 | 10–12 | medium | Americká tajná služba CIA kedysi postavila maličkého lietajúceho špióna. Na aký hmyz vyzeral? | Na vážku (Na včelu / Na muchu / Na motýľa / Na vážku) | pass |
| spy-06 | 10–12 | medium | Čím sa preslávil Samuel Morse, po ktorom sa volá Morseova abeceda, skôr než pomohol vynájsť telegraf? | Maľovaním portrétov (Pečením chleba / Maľovaním portrétov / Liečením zvierat / Stavaním lodí) | pass |
