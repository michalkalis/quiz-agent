# #260 — Pripomienky testerov 2026-12-13: potvrdenie odpovede, koniec nahrávania, preklad

**Triage:** bug + enhancement · done
**Status:** 2026-12-25: všetko zlúčené a v App Store (1.4); preklad otázky na obrazovke (260.4) founder odložil. Predošlé označenie: bug + enhancement · in-progress
**Zdroj:** founder 2026-12-13 (pripomienky testerov). Otázky foundera sú na rozhodovacej stránke „Nastavenia hry: prehľad a pripomienky testerov 13. 12.“ (lokálna, `docs/artifacts/decisions/`). Jednoduchšie otázky a ukrajinčina: #261 — Priame, jednoduché otázky.

## Stav hry podľa nastavení (overené v kóde 2026-12-13)

Dlaždica „Hlasom“ = hra nie je tichá. Dlaždica „Na čas“ = rýchla hra.

| | Hlasom zap., Na čas vyp. | Hlasom zap., Na čas zap. | Hlasom vyp., Na čas vyp. | Hlasom vyp., Na čas zap. |
|---|---|---|---|---|
| Otázka | číta sa | číta sa | len text | len text |
| Čas | bez odpočtu, mikrofón po čase na premýšľanie (10 s) | čiara času (5/10/20/30 s) | bez limitu | čiara času |
| Potvrdenie odpovede | po hlasovej odpovedi | po hlasovej odpovedi | nie | nie |
| Výsledok | s vysvetlením a zdrojom, vysvetlenie nahlas | s vysvetlením a zdrojom, nahlas len verdikt | s vysvetlením a zdrojom, ticho | s vysvetlením a zdrojom, ticho |
| Ďalšia otázka | hneď po dočítaní vysvetlenia | hneď po verdikte | 3 s | 3 s |
| Čas vyprší | – | výsledok ako pri zlej odpovedi | – | výsledok ako pri zlej odpovedi |
| Tlačidlo Preskočiť | rovno ďalšia otázka | rovno ďalšia otázka + 4 s poznámka so správnou odpoveďou | rovno ďalšia otázka | rovno ďalšia otázka + 4 s poznámka |

(Stav po #260.5; nastavenie „Automatický posun“: predvolené „Hneď po verdikte“ znamená správanie z tabuľky, 8 s a 15 s sa počítajú od konca hovoreného, „čakať na ďalšiu“ ostáva.)

Hra spolu má vlastné nastavenia a dlaždice sa na ňu nevzťahujú.

## Časti

### 260.1 Vysvetlenie v hre na čas — rozhodnuté v 260.5
(Pôvodne: rýchla hra vysvetlenie neukazuje ani nečíta (`resultShowsExplanation`, `readsExplanationOnResult`). Testeri mali build pred #257 — Úvod ako nastavenie hry. Rozhodnutie foundera 2026-12-13: ukazuje sa vždy, číta sa len pri Hlasom zap. a Na čas vyp.)

### 260.5 Výsledok a preskočenie (PR `feat/260-result-flow`, rozhodnutia foundera 2026-12-13, len hra sama)
- Vysvetlenie a zdroj sú na výsledku v každom režime vrátane Na čas. Nahlas sa vysvetlenie číta len pri Hlasom zap. a Na čas vyp.; v Na čas pribudla len viditeľnosť, nie nový ovládací prvok (tlačidlo „Vypočuť“ tam ostáva skryté).
- Keď appka hovorí (Hlasom zap., čítanie nevypnuté), ďalšia otázka ide hneď po konci hovoreného verdiktu (a pri Na čas vyp. aj vysvetlenia), bez pauzy. Keď sa nič nehovorí, výsledok ostane 3 s (bolo 5) a posunie sa sám; ťuknutie na Ďalej ide skôr, dotyk výsledok drží ako doteraz.
- Čas vyprší bez odpovede (Hlasom zap. aj vyp.): normálny výsledok ako pri zlej odpovedi (správna odpoveď, vysvetlenie, zdroj; riadok „tvoja odpoveď“ sa vynechá), namiesto 4 s poznámky. Počíta sa ako nesprávna.
- Preskočenie tlačidlom, hlasovým povelom alebo na hárku bez odpovede nikdy neukáže výsledok, v žiadnom režime; počíta sa ako doteraz (skóre, štatistika, prehľad). 4 s poznámka so správnou odpoveďou ostáva len pri Na čas zap.
- Denná výzva nemá výnimku (rozhodnutie foundera 2026-12-13): preskočenie v nej ide rovno na ďalšiu otázku bez výsledku, ako inde; preskočená otázka ostáva v zozname na konci a počíta sa ako nesprávna. Pruh davu („Nikto iný to nevedel.“) sa ukazuje len na výsledku zodpovedanej otázky (RS-25). „Ukáž odpovede na konci“ ostáva bez výsledku po každej otázke; v ňom už po vypršaní času nepribudne poznámka so správnou odpoveďou.
- Texty: nová ani zmenená žiadna; zrušený nepoužívaný reťazec „Čas vypršal, správne: …“.

### 260.2 Potvrdenie odpovede: 1 s, bez odpočtu, zhovievavejšie „znova“
Rozhodnutie foundera: po prečítaní odpovede čakať najviac 1 s, odpočet v tlačidle nezobrazovať, „znova“ rozpoznať aj pri nepresnom znení; vo všetkých režimoch.
- Dnes: 5 s až po nábehu poslucháča povelov (rozpočet 4 s), reč na hárku drží odpočet až 10 s a potom beží nové celé okno.
- 2026-12-14: okno uvoľnené na 3 s (issue #263 — beta feedback 2026-12-14).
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

## TODO detail (migrované z TODO.md 2026-12-25)

> - [ ] **Nápad: preklad otázky na obrazovke** (founder 2026-12-13: zatiaľ neriešiť) — druhý menší text pod otázkou v inom jazyku, len vizuálne; odhad a možnosti v [#260](../issues/issue-260-tester-feedback-2026-12-13.md), časť 260.4
>
> - [~] **#260 — Pripomienky testerov 2026-12-13: potvrdenie odpovede, koniec nahrávania, preklad** (founder 2026-12-13) — potvrdenie čaká 1 s bez odpočtu a „znova“ je zhovievavejšie, nahrávanie sa ukončí aj pri hluku (oboje v PR); preklad otázky na obrazovke a výsledok v hre na čas čakajú na rozhodnutie — [plán](../issues/issue-260-tester-feedback-2026-12-13.md)
