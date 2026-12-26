# #263 — Pripomienky z bety 2026-12-14: hlas, povely a obrazovka kvízu v aute

**Triage:** bug + enhancement · in-progress
**Status:** 2026-12-25: všetko z decembra je v App Store. Ostáva zlúčiť nahrávanie počas čítania (PR #1261), vyhodnotiť z neho povely počas čítania a povely potichu.
**Zdroj:** founder 2026-12-14, jazda autom s najnovším beta buildom (hra po ukrajinsky aj po slovensky). Súvisí: #260 — Pripomienky testerov 2026-12-13, #262 — Samostatné testovanie hlasu z nahrávok bety, #257 — Úvod ako nastavenie hry a živé hlasové tlačidlá.

## Pripomienky a príčiny (z kódu, 2026-12-14)

| # | Pripomienka | Príčina | Istota | Krok |
|---|---|---|---|---|
| 1 | Ukrajinská odpoveď sa na potvrdení číta po rusky | Pre `uk` server neposiela hlasovej službe jazyk; model ho pri krátkej cyrilike háda | pravdepodobné | 263.3 |
| 2 | Niektoré otázky s možnosťami veľmi potichu (uk) | Hlasitosť sa vyrovnáva podľa špičky, nie podľa vnímanej hlasitosti; uk sa nikdy nemerala | pravdepodobné | 263.4 |
| 3 | Iný hlas a hlasitosť pri „premýšľaj“, „odpovedaj“ | Nahrávky povelov sú z 11-24 až 12-01 (starší model), otázky sk/cs/en číta od 12-07 novší model; nie je to zámer | pravdepodobné | 263.4 |
| 4 | Skáče hlasitosť, na displeji auta blikol hovor | Potláčanie ozveny pri zapnutí mikrofónu prepne telefón do režimu hovoru; druhý kandidát je automatický pokus, ktorý počas kvízu mení nastavenie zvuku | odhad, treba dáta zo zariadenia | 263.6 |
| 5 | Na „znova“ nie je čas; povely už počas čítania | Okno skrátené z 5 s na 1 s (#260.2); počas čítania sa nepočúva vôbec | potvrdené | 263.2, 263.8 |
| 6 | Pri hovorení povelu žiadna odozva, po dopovedaní ticho | Guľa má pri počúvaní povelov stálu úroveň (nie mikrofón); plnenie tlačidla odstránené 12-10 (PR #1205); potvrdzovací tón je tichý a hrá len po rozpoznaní | potvrdené | 263.5 |
| 7 | Oranžový text nad tlačidlami, posúva kartu | „Nebolo ti rozumieť“ po nerozpoznanom povele, bliká a mení výšku | potvrdené | 263.1 |
| 8 | Riadok s modelom a prekladom, sivý pásik | Riadok je zapnutý pre všetky beta buildy; pásik je ukazovateľ spracovania | potvrdené / pravdepodobné | 263.1 |
| 9 | Po odpovedi žiadny ukazovateľ spracovania | Je ním len ten 3-bodový sivý pásik | potvrdené | 263.1 |
| 10 | Chýba signál po „odpovedaj“ | Tón sa spúšťa vždy, ale je o 12 LU tichší než reč, trvá 140 ms a hrá skôr, než auto obnoví prehrávanie | pravdepodobné | 263.4 |
| 11 | Odpoveď zo zadnej sedačky = „bez odpovede“ | Tichý hlas neprejde prahom detektora (7 dB nad hlukom); server neistý prepis zahodí; v hre na čas je to hneď zlá odpoveď | pravdepodobné, nemerané | 263.7 |

## Kroky

### 263.1 Obrazovka kvízu (PR `fix/263-quiz-screen-beta-feedback`)
Riadok s modelom len v Debug buildoch (hodnotenie otázky v bete ostáva). Namiesto sivého pásika viditeľný ukazovateľ bez textu v hlavnom tlačidle, bez zmeny výšky. Text „Nebolo ti rozumieť“ preč, nerozpoznaný povel ukáže len jantárová žiara.

### 263.2 Potvrdenie odpovede: 3 s (PR `fix/263-confirm-window-3s`)
Okno 1 s → 3 s pri živom poslucháčovi, najneskôr 4 s po dočítaní, reč drží 3 s. Ostatné z #260.2 ostáva (bez odpočtu, zhovievavé „znova“).

### 263.3 Ukrajinčina vždy po ukrajinsky (PR `fix/uk-tts-forced-language`, server)
Pri `uk` poslať hlasovej službe jazyk výslovne. Model, hlas ani nastavenia hlasu sa nemenia. Ak ruský zostane aj text na obrazovke, príčina je v prepise reči, nie v čítaní: overiť na nahrávkach z jazdy.

### 263.4 Jedna hlasitosť a jeden hlas
- Server: vyrovnávať podľa vnímanej hlasitosti (LUFS) namiesto špičky; rozhodnúť, čo s nahrávkami v cache (prepočítať bez novej syntézy, ak sa dá).
- Nahrávky povelov (`PhasePrompts`) vyrobiť znova tým istým modelom a hlasom, akým sa čítajú otázky v danom jazyku, a na rovnakú hlasitosť. Malá útrata ElevenLabs (desiatky krátkych nahrávok).
- Tón „mikrofón je otvorený“: hlasnejší a dlhší, zahrať až keď mikrofón naozaj beží. Mení rozhodnutie z 11-21 (tiché tóny): potvrdiť s founderom.
- Zmerať ukrajinčinu rovnako ako en/sk/cs.

### 263.5 Odozva pri hlasovom povele
- Guľa sa hýbe podľa skutočnej úrovne mikrofónu aj pri počúvaní povelov (poslucháč dnes úroveň nehlási).
- Tlačidlo sa zvýrazňuje, kým sa povel rozpoznáva (údaj `CommandHeard.inProgress` sa stále počíta). Vracia to, čo PR #1205 z 12-10 odstránil: founder to 12-14 žiada znova.
- Po dopovedaní zreteľný signál, aj keď povel nebol rozpoznaný (dnes tón len po zhode, potichu).
- Skúšobná obrazovka na povely v diagnostike bety: len ak nebude stačiť bežná beta.

### 263.6 Hovor na displeji auta a skákanie hlasitosti
Najprv dáta: záznamy z jazdy foundera (trasa zvuku, zapnutie potláčania ozveny, zásahy automatického pokusu). Až potom oprava. Kandidáti: nezapínať potláčanie ozveny, keď je pripojené auto; automatický pokus nemeniť nastavenie zvuku počas kvízu v aute.

### 263.7 Tiché odpovede (zadná sedačka)
Cez #262 — Samostatné testovanie hlasu z nahrávok bety: prehrať nahrávky z tejto jazdy a zmerať, kde sa odpoveď stratila (detektor, alebo odmietnutie na serveri). Kandidáti: neistý prepis ukázať na potvrdení namiesto zahodenia; jeden automatický pokus navyše aj vtedy, keď detektor nič nezachytil, ale nahrávka nie je ticho.

### 263.8 Povely už počas čítania (čaká na rozhodnutie)
„Znova“ počas čítania odpovede a „odpovedz“ počas čítania otázky. Spoľahlivo to ide len s potláčaním ozveny, a to je v aute cez Bluetooth práve príčina režimu hovoru (bod 4). Bez neho appka počuje vlastný hlas z reproduktorov auta. Možnosť na preskúmanie: počúvať bez potláčania ozveny a čítaný text z prepisu odfiltrovať; treba vyskúšať na nahrávkach.
- Výskum: [2026-12-15-voice-commands-during-playback](../research/2026-12-15-voice-commands-during-playback.md) (poradie: filter textu a úrovne na surovom mikrofóne, potom softvérové potláčanie ozveny s našou rečou ako referenciou, tlačidlá na volante ako doplnok).
- Krok 1, nahrávky (PR `feat/263-readout-recording-diagnostic`): prepínač v diagnostike bety „Record during read-out“ (predvolene vypnutý). Na trasách bez potláčania ozveny drží mikrofón počas čítania otázky, verdiktu a vysvetlenia, ukladá surový zvuk (natívna frekvencia, max 60 s) s tým, čo hralo a kedy, a posiela ho ako `voice_samples` druhu `readout` (R2 `voice-samples/readout/…`, zoznam `?kind=readout`). Nič nerozpoznáva. Ďalej: jazda podľa scenára z výskumu, potom meranie offline.
- Krok 1b, nahrávanie samo (PR `feat/263-auto-readout-recording`, founder 2026-12-15): 3. a 4. kvíz buildu, ktorý by naozaj nahrával (trasa bez potláčania ozveny, zvuk zapnutý, mikrofón povolený; reproduktor iPhonu a tichý kvíz sa nerátajú), nahráva aj bez prepínača. Len beta a len s „Save answer recordings“ zapnutým; nový build počíta odznova. Pred prvou otázkou jedna veta v hlase appky (`readout-recording`), v strede lišty kvízu „Nahrávam“, udalosť `readout_auto_recording`.

## Rozhodnutia foundera 2026-12-14 (rozhodovacia stránka)
- Testovací prepínač „Voice processing on car audio“ ostáva; founder ho vypol. Odstrániť až po ďalšom teste bez problémov.
- Tlačidlo sa počas povelu **neplní** (odstránenie z 12-10 platí). Guľa v tlačidle má reagovať na hlas pri každom povele, aj nerozpoznanom.
- Zvukové signály zreteľné, o trochu tichšie než hlas appky.
- Nerozpoznaný povel: slabý krátky „bzzz“ tón, ktorý neruší, a jemná žiara.
- Po „odpovedaj“ (a signáli) musí appka nahrávať **hneď**. V aute sa viackrát stratil začiatok odpovede, lebo nahrávanie nabehlo až po chvíli. Nový krok 263.9.
- Povely počas čítania: preskúmať cestu bez režimu hovoru na nahrávkach (263.8).
- Neistý prepis: ukázať, čo appka počula, a nechať potvrdiť; ak nerozumela vôbec nič, spýtať sa ešte raz (263.7).
- Hlasové povely treba hovoriť oveľa hlasnejšie než odpovede. Nový krok 263.10.
- Nové nahovorenie povelov rovnakým hlasom (263.4c): **odložené**, founder 2026-12-14: „nechaj ako je“, vypočutie 48 nahrávok teraz nie je priorita. Nahrávky sú pripravené v rozpracovanom PR `fix/263-phase-prompts-same-voice`.

### 263.9 Nahrávanie hneď po „odpovedaj“
Zmerať oneskorenie medzi koncom povelu a živým mikrofónom z dát z jazdy, potom ho odstrániť (mikrofón pripraviť už počas povelu). Signál zahrať až pri živom mikrofóne a nesmie zdržať začiatok nahrávania.
Hotovo v PR `fix/263-instant-recording-after-prompt`: mikrofón beží (bez ukladania a bez prepisu) už počas „Answer.“, odpoveď sa ukladá hneď po ochrannej pauze trasy (dozvuk z reproduktorov), tón zaznie až vtedy. Hladina hluku sa berie spred výzvy, takže slovo povedané hneď sa nestratí v kalibrácii; tón sa nepočíta ako reč. Len na trasách bez potláčania ozveny (auto A2DP, CarPlay, AirPlay, kábel). Meranie: `answer_captured.mic_warm`, `prompt_to_capture_ms`. Overiť v aute.
- Reproduktor telefónu, slúchadlo, handsfree hovor a vynútené potláčanie ozveny: ostáva starý postup (mikrofón dole počas „Answer.“, studený štart po ňom), lebo výzva pod motorom s potláčaním ozveny by mala inú hlasitosť. Zrýchlenie pre túto trasu je ďalší krok až po teste hlasitosti na zariadení.

### 263.10 Povely potichu
Zistiť, prečo poslucháč povelov potrebuje hlasnejšiu reč než nahrávanie odpovede (úroveň vstupu, prahy rozpoznávača, chýbajúce zosilnenie) a vyrovnať to.

## Stav
- 2026-12-14, server (nasadené a overené): zosilnenie hlasu opravené, 626 tichých nahrávok zosilnených (zálohy pod `tts-backup-2026-12-14/`), ukrajinčina sa hlasovej službe posiela s jazykom. Že ruština už nezaznie, potvrdí až hra po ukrajinsky.
- Hovor na displeji auta: founder mal zapnutý testovací prepínač (všetkých 92 odpovedí s vynúteným potláčaním ozveny); vypol ho. Pozor: 11. 12. bolo potláčanie na tejto trase zapnuté aj bez prepínača, vypnutie teda nemusí v jeho aute nič zmeniť.
- 2026-12-14, appka (zlúčené, čaká na betu a skúšku v aute): 263.2 tri sekundy na „znova“; 263.9 nahrávanie hneď po „odpovedaj“; 263.5 odozva pri povele (guľa podľa hlasu, signály, bzučanie); 263.1 obrazovka kvízu (koliesko, riadok s modelom len v Debug, bez „Nebolo ti rozumieť“).
- 2026-12-15, 263.7 tiché odpovede. Rozbor 92 nahrávok z jazdy: 9 stratených (1 ticho, 2 prázdny prepis, 3 rozhovor v aute, 3 nesedeli na možnosť); čas ani raz nevypršal sám, appka vždy najprv nerozumela. Prepis robí OpenAI gpt-transcribe, ElevenLabs je len záloha pri prázdnom výsledku; kontrola istoty prepisu je mŕtvy kód (služba istotu neposiela).
  - Server (nasadené, overené prehratím 9 stratených nahrávok: „Дуріан“ a „Теніс“ zachránené, 0 zmien pri 29 uložených odpovediach s možnosťami): záložný prepis dostáva slová možností; priraďovanie k možnostiam zvláda predložku, zopakované slovo, skloňovanie a zámenu prvej znelej/neznelej spoluhlásky; odpoveď nesie `answer_uncertain`, odmietnutie `heard`.
  - Rozhodnutie foundera 2026-12-15: počutý text je vždy bežná odpoveď („nemusis posudzovat ci zachytene slova su odpoved alebo nie“), neistý prepis má bežné 3 s. Server už hlasový prepis neodmieta ako „nie odpoveď“ (nasadené; `answer_evaluated.was_unclear`). Zostáva: ticho → zopakovanie, „preskočiť“, slovo mimo možností → otázka „ktorú možnosť?“. Samostatná obrazovka „počula som toto“ odpadá. Hra spolu má vlastnú cestu, nezmenená.
  - Appka (zlúčené, čaká na betu): v hre na čas jedno zopakovanie pri nezachytenej odpovedi, aj pri tichu; druhý neúspech = zlá odpoveď. Udalosť `answer_retry`, `quick_answer_timed_out.retried`.
- 2026-12-15, 263.8 povely počas čítania. Prieskum: `docs/research/2026-12-15-voice-commands-during-playback.md` (bez režimu hovoru to nerobí žiadny produkt; poradie: filter povelov podľa čítaného textu a hlasitosti, vlastné potlačenie ozveny, tlačidlá na volante). Zlúčené: testovací prepínač „Record during read-out“ (len beta, predvolene vypnutý), nahrávky idú do `voice-samples/readout/`. Ďalej: jazda so zapnutým prepínačom (povely na začiatku, v strede a na konci viet), potom meranie; latka aspoň 90 % zachytených povelov a najviac 1 falošný na 50 otázok.
- 2026-12-15, hudba sa pri štarte kvízu nepauzne (founder): od #243.1 (kvíz hudbu zastaví namiesto stíšenia, 2026-11-24) sa režim prepínal na už aktívnom zvuku, takže iOS hudbu nezastavil. Oprava v PR (zvuk sa pri štarte kvízu vypne a zapne nanovo); overiteľné len na telefóne.
- Odložené founderom: 263.4c povely rovnakým hlasom.
- Otvorené: 263.10 povely potichu (jazda bez vynúteného potláčania ozveny); 14 z 19 odpovedí zastavených limitom malo hlas už v prvých 0,6 s, počas merania hluku, takže sa nezistil koniec reči (pozrieť po bete s okamžitým nahrávaním).
- Kratšia a spoľahlivejšia kontrola iOS appky: samostatná session „d1“ (zadanie odovzdané founderovi 2026-12-15).
- Skúška v aute má potvrdiť: žiadny hovor na displeji, začiatok odpovede sa nestráca, signály a bzučanie počuť, guľu nerozhýbe hluk motora, stihne sa „znova“, zopakovanie v hre na čas, hudba sa pri štarte kvízu zastaví, so zapnutým nahrávaním počas čítania sa zvuk nepresunie z auta.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#263 — Pripomienky z bety 2026-12-14: hlas, povely a obrazovka kvízu v aute** (founder 2026-12-14) — server opravený (hlasitosť, ukrajinčina, záchrana tichých odpovedí, počutý text je vždy odpoveď); v appke zlúčené všetky úpravy z 12-14 a 12-15 okrem opravy hudby pri štarte kvízu (v PR); čaká na betu a skúšku v aute; potom povely počas čítania (meranie na nahrávkach) a povely potichu — [plán](../issues/issue-263-beta-feedback-2026-12-14.md)
