# #260 — Pripomienky testerov 2026-12-13: potvrdenie odpovede, koniec nahrávania, preklad

**Triage:** bug + enhancement · in-progress
**Zdroj:** founder 2026-12-13 (pripomienky testerov). Otázky foundera sú na rozhodovacej stránke „Nastavenia hry: prehľad a pripomienky testerov 13. 12.“ (lokálna, `docs/artifacts/decisions/`). Jednoduchšie otázky a ukrajinčina: #261 — Priame, jednoduché otázky.

## Stav hry podľa nastavení (overené v kóde 2026-12-13)

Dlaždica „Hlasom“ = hra nie je tichá. Dlaždica „Na čas“ = rýchla hra.

| | Hlasom zap., Na čas vyp. | Hlasom zap., Na čas zap. | Hlasom vyp., Na čas vyp. | Hlasom vyp., Na čas zap. |
|---|---|---|---|---|
| Otázka | číta sa | číta sa | len text | len text |
| Čas | bez odpočtu, mikrofón po čase na premýšľanie (10 s) | čiara času (5/10/20/30 s) | bez limitu | čiara času |
| Potvrdenie odpovede | po hlasovej odpovedi | po hlasovej odpovedi | nie | nie |
| Výsledok | s vysvetlením a zdrojom, vysvetlenie nahlas | bez vysvetlenia, len verdikt nahlas | s vysvetlením, ticho | bez vysvetlenia, ticho |
| Ďalšia otázka | 3 s po dočítaní | 3 s po verdikte | 5 s | 5 s |

Hra spolu má vlastné nastavenia a dlaždice sa na ňu nevzťahujú.

## Časti

### 260.1 Vysvetlenie v hre na čas — bez zmeny
Rýchla hra vysvetlenie neukazuje ani nečíta (`resultShowsExplanation`, `readsExplanationOnResult`). Testeri mali build pred #257 — Úvod ako nastavenie hry. Otvorené u foundera: nechať bez vysvetlenia, alebo jedna krátka veta.

### 260.2 Potvrdenie odpovede: 1 s, bez odpočtu, zhovievavejšie „znova“
Rozhodnutie foundera: po prečítaní odpovede čakať najviac 1 s, odpočet v tlačidle nezobrazovať, „znova“ rozpoznať aj pri nepresnom znení; vo všetkých režimoch.
- Dnes: 5 s až po nábehu poslucháča povelov (rozpočet 4 s), reč na hárku drží odpočet až 10 s a potom beží nové celé okno.
- Krok a (PR `fix/260-confirm-wait-1s`): okno 1 s od konca čítania a živého poslucháča, najneskôr 2 s po konci čítania; reč drží najviac 2 s, potom potvrdenie; tlačidlo bez odpočtu; nižšie prahy a predpony pre „znova“ len na tomto hárku, s testom proti falošnému spusteniu na krátkych odpovediach.
- Krok b (po a): počúvať „znova“ už počas čítania odpovede a byť zhovievavejší pri hlasnej reči. Len keď beží potlačenie ozveny (nie cez Bluetooth v aute, CarPlay, AirPlay), text čítanej odpovede sa z prepisu odstráni.

### 260.3 Koniec nahrávania odpovede
- Príčina (z kódu): úroveň hluku sa meria len prvých 0,3 s a počas „reči“ sa neaktualizuje; keď hluk stúpne, reč sa nikdy neuvoľní a nahrávanie beží do skrytého stropu 8 s. Prahy sa nemenili od 2026-09-24; lepšie správanie spred 2026-10-16 patrilo serverovému ukončeniu ElevenLabs.
- Oprava (PR `fix/260-end-of-speech`): priebežný odhad hluku a uvoľnenie pri ustálenej úrovni, strop 5 s od začiatku reči, testy na hluk po kalibrácii, tichú miestnosť a odpoveď s pauzou.
- Treba skúšku na telefóne. Porovnať neurónový a energetický detektor z dát `answer_captured`; prípadné prepnutie predvoleného je zmena na serveri.

### 260.4 Preklad otázky na obrazovke (len odhad, čaká na foundera)
- Otázka v odpovedi servera nesie len text v jazyku hry. Prepojené verzie existujú medzi angličtinou a jej prekladmi do sk/cs (asi 2 900); otázky písané rovno v sk/cs (asi 820) a uk (300) nemajú náprotivok.
- Smer: preklad uložený vopred pri otázke (nové voliteľné pole v odpovedi, bez volania modelu počas hry), v appke druhý menší text pod otázkou; číta sa a hodnotí len hlavný jazyk. Preklad počas hry na serveri ani preklad v telefóne nie (cena a rýchlosť, neoverená kvalita).
- Otvorené u foundera: vzhľad (pod otázkou / na ťuknutie) a jazyk prekladu; od toho závisí počet prekladov na doplnenie (asi 1 100 až 6 500).

## Hotovo, keď
- 260.2 a 260.3 zlúčené, founder ich vyskúšal na telefóne v bete.
- 260.1 a 260.4 rozhodnuté founderom.
