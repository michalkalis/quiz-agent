# #257 — Úvod ako nastavenie hry a živé hlasové tlačidlá

**Triage:** enhancement · done
**Status:** 2026-12-25: všetkých deväť krokov je v App Store od 1.4. Predošlé označenie: enhancement · built 2026-12-09 (všetkých deväť krokov zlúčených, server nasadený; čaká na betu a skúšku na telefóne)
**Zdroj:** founder 2026-12-08, šesť stránok `/decide` v session quiz-agent-70 (odpovede z toho istého dňa).
**Nadväzuje:** #253 (Úvodné nastavenie pred hraním, jednoduchší Úvod: toto ho nahrádza), #122 (spätná väzba na hlasové povely a slovo „štart“), #243 (hlasová navigácia), #254 (vizuálne pravidlá).
**Živá ukážka schválenej podoby:** [`docs/design/variants/issue-257-living-voice-buttons.html`](../design/variants/issue-257-living-voice-buttons.html) (otvor v prehliadači, reaguje na mikrofón).

## Cieľ

Veľké zjednodušenie. Úvod je obrazovka, kde si hráč nastaví hru a spustí ju. Hlasové tlačidlá samy ukazujú, čo treba povedať a že appka počúva, takže pás s nápovedami nad tlačidlami v hre zaniká.

## Rozhodnutia foundera (2026-12-08)

| Téma | Rozhodnutie |
|---|---|
| Úvod | Riadky, bez balíčka kariet. Hore dve dlaždice vedľa seba: „Hlasom“ a „Na čas“, s obrázkami z úvodného nastavenia (`setup-voice`, `setup-timed`). |
| Predvolené | „Hlasom“ vypnuté, „Na čas“ zapnuté. |
| Dlaždice | Animácia, ktorá na ne upozorní. Každá zmena stavu má haptiku a animuje všetko, čo sa mení (aj Štart). |
| Riadky | Kategória v jednom riadku, Náročnosť v jednom riadku. Hlasitosť sa vysunie pod Náročnosťou, keď je hlas zapnutý. |
| Na čas | Zapnutie zmení dlaždicu a rovnako animovane ako hlasitosť vysunie riadok s časovým limitom na otázku. |
| Hlasitosť | Mení hlasitosť telefónu, nie len hlas appky. **Neoverené:** iOS ju dovolí meniť len cez vlastný posuvník od Apple, ktorého vzhľad sa dá upraviť len čiastočne; overiť pri stavbe. |
| Pamätanie | Nastavenia z Úvodu ostávajú z minulého spustenia. Hráči, ktorí už hlas majú zapnutý, ho majú zapnutý ďalej. |
| S deťmi | Prepínač na Úvode nad výberom kategórie, s obrázkom `setup-kids`. Nie je to dlaždica: je menej dôležitý než „Hlasom“ a „Na čas“. Po zapnutí sa kategória mení na tému a vek, náročnosť a počet otázok miznú (ako dnes). |
| Multiplayer | Tlačidlo „Multiplayer“ vedľa Štartu (názov vybral founder). Otvorí okno hry spolu: založiť hru alebo sa pridať. |
| Hra nablízku | Keď je nablízku hra, Úvod to ukáže. Pri viacerých hrách bez mien hostiteľov, len text v zmysle „Nablízku je viac hier“. |
| Spodná lišta | Dve karty: Hraj a Profil. Karta „Spolu“ zaniká, hra spolu sa otvára z Úvodu. |
| Tmavý vzhľad | Hlavné tlačidlo je svetlé, orb pod slovom ostáva. |
| Skryté nastavenia | Nevýrazné „Všetky nastavenia hry“ rozbalí: počet otázok, jazyk, kedy ukázať odpovede. Otázky s obrázkami sa nezobrazujú (ešte ich nemáme). |
| Úplné nastavenia | Ozubené koliesko vpravo hore ostáva (mikrofón, povely, zvuky, účet…). Okno „Ako hráš“ zaniká. |
| Povolenia | Zapnutie „Hlasom“ najprv ukáže naše okno s vysvetlením (mikrofón, rozpoznávanie reči), až potom systémové otázky. |
| Úvodné nastavenie (#253) | Zrušiť celé, nahradí ho nový Úvod. |
| Hlasový Štart | Áno, keď je „Hlasom“ zapnuté. |
| Podoba tlačidla | Pastelový orb pod slovom, celý vnútri tlačidla, slovo v strede. Nič nežiari okolo tlačidla. Po slove beží svetlo („povedz ma“). |
| Reakcia | Orb žije podľa hlasitosti. Tlačidlo, ktorého povel telefón práve rozpoznáva, sa postupne plní; po rozpoznaní krátko zozelenie. |
| Hlavné a vedľajšie | Hlavné (Štart, Odpovedz) tmavé telo. Vedľajšie (Ďalšia, Zopakuj) biele bez obrysu. Každé má svoj jemný odtieň: Odpovedz zelený, Ďalšia modrý, Zopakuj fialový. Ružová ostáva pre nahrávanie odpovede. |
| Hra: pás | Pás s nápovedami zaniká. „Vyhodnocujem“ je len nízky nevýrazný pásik postupu. |
| Hra: tlačidlá | „Ďalšia“ napísaná slovom. „Zopakuj“ vpravo hore pri otázke, nie dole. Písanie ako ikona. Odpočet premýšľania v tlačidle „Odpovedz“. |
| Hra: odpoveď | Možnosť sa zvýrazňuje, ako ju appka rozpoznáva. Tlačidlo Stop zaniká; ťuknutie na „Počúvam“ nahrávanie ukončí (poistka do hluku). |
| Hra: pokyny | Hovorí ich hlas: po dočítaní „premýšľaj“, po vypršaní času „odpovedaj“ a krátky tón. |
| Tlačidlo: rozpoznávanie | Farba sa rozleje po celom tlačidle, bez postupujúcej hrany (founder 2026-12-08: mäkká hrana len ak je signál plynulý; rozpoznanie prichádza v skokoch, preto možnosť C). |
| Texty | Nadpis v nastaveniach znie „Všetky nastavenia kvízu“ (pravidlo textov: kvíz, nie hra). |
| Vydanie | Founder 2026-12-08: táto verzia ide čo najskôr do bety a potom do App Store. |

Rozhodnutie z mojej strany (bežná vec vzhľadu): vedľajšie tlačidlo na bielej karte má svetlosivé telo, inak by na bielom zaniklo.

## Ako to dnes funguje (stav 2026-12-08)

- Hlas a hra na čas sa prepínajú v okne „Ako hráš“; na Úvode sú len ako sivý súhrn. Sú to dva nezávislé prepínače.
- Povely rozpoznáva telefón sám a priebežne: appka už má stav „počuje / rozpoznáva slovo / rozpoznané / nerozumel“ a živú hlasitosť pri nahrávaní odpovede. **Neoverené:** či je živá hlasitosť dostupná aj počas počúvania povelov.
- Na Úvode appka nepočúva. Slovo „štart“ bolo ako povel vyradené 2026-11-22 (dôvody: #122 — spätná väzba na hlasové povely a slovo „štart“).
- Slovenčina beží na diktovacom rozpoznávaní, nie na rýchlejšom (to slovenčinu nevie).
- Hlasitosť hlasu dnes v appke nie je vôbec.

## Kroky (jeden krok = jeden PR)

1. **257.1 Živé tlačidlo** (PR otvorená, čaká na pohľad foundera; zdroj `LivingVoiceButton`, ukážka Nastavenia → Developer → Voice buttons) ako spoločný prvok: orb pod slovom, svetlo po slove, plnenie, hlavné a vedľajšie, odtiene, stav „rozpoznané“. Pri obmedzenom pohybe stojí. Hotové, keď ho founder vidí v simulátore vo svetlom aj tmavom vzhľade vedľa živej ukážky.
2. **257.2 Hra:** nový spodný rad, „Zopakuj“ pri otázke, pás preč, pásik „Vyhodnocujem“, ťuk na „Počúvam“ ukončí nahrávanie, zvýraznenie možnosti, hovorené pokyny a tón. Stavy, ktoré pás hovoril navyše (povely vypnuté, mikrofón zakázaný, „nerozumel som“), musia mať nové miesto. **Stav 2026-12-08:** hotové vo vetve `feat/257-quiz-voice-buttons` (na vetve 257.1): spodný rad, „Zopakuj“ na karte, pás zrušený (ostáva len v hre spolu), pásik „Vyhodnocujem“, ťuk na „Počúvam“, zvýraznenie možnosti sa nerobilo (zostáva pôvodné). Hovorené pokyny a tón už existujú (`PhasePrompt`), bez zmeny.
3. **257.3 Úvod:** dlaždice, riadky, časový limit, hlasitosť, prepínač „S deťmi“, skrytá skupina, haptika a animácie, zánik okna „Ako hráš“.
4. **257.4 Povolenia** pri zapnutí „Hlasom“: naše okno, potom systém; čo keď hráč odmietne. **Hotové** (vetva `feat/257-voice-permissions-no-setup`): odmietnutie alebo „Teraz nie“ nechá hlas vypnutý s riadkom pod dlaždicami, odmietnuté systémom ponúkne Nastavenia.
5. **257.5 Hlasový Štart** na Úvode: počúva len pri zapnutom hlase a len kým je Úvod na obrazovke. **Hotové** (vetva `feat/257-voice-start`): okno `.home` v povelovom poslucháči kvízu (slovo „štart“ / start / старт), Štart je živé tlačidlo (počúva, rozlievanie pri rozpoznávaní), udalosť `home_voice_start`; mikrofón sa pustí hneď pri začiatku štartu. Na skutočnom telefóne treba overiť rozpoznanie slova a pustenie mikrofónu.
6. **257.6 Zrušenie úvodného nastavenia** z #253, nový hráč ide rovno na Úvod. **Hotové** (vetva `feat/257-voice-permissions-no-setup`): nastavenie, jeho brána, obrazovky, RS-49 a snímky sú preč; súhlas s AI službami presunutý ako poznámka pod Štartom na Úvode, `completeOnboarding` sa volá pri prvom zobrazení Úvodu, riadok „Replay intro“ v Nastaveniach zrušený.
7. **257.7 Vizuálne pravidlá** (pravidlo 35 zapísané v `visual-style.md`, katalóg ostáva na `/design-sync`): výnimka pre hlasové tlačidlá z pravidiel o prechodoch farieb a pulzovaní, zápis do `docs/design/visual-style.md` a katalógu.
8. **257.8 Multiplayer na Úvode:** tlačidlo vedľa Štartu, okno hry spolu, oznam o hre nablízku, spodná lišta s dvoma kartami, zánik karty „Spolu“. Odkazy a QR kódy na pridanie sa musia fungovať ďalej.
9. **257.9 Multiplayer s deťmi** (founder 2026-12-08: hneď po novom Úvode, ako posledný krok). Server prestane hru spolu s deťmi odmietať; hostiteľ vyberie detskú tému a vek; čakáreň hostiteľa aj hostí ukáže tému a vek namiesto náročnosti a počtu otázok; dlhšie časy podľa veku; koniec hry bez poradia a bodov za rýchlosť, každý vidí, čo vedel (founder: páči sa mu to, ak to neprinesie veľa komplikácií; ide o jednu podobu záverečnej obrazovky navyše). Dovtedy je pri zapnutom „S deťmi“ tlačidlo Multiplayer skryté. Von až s dostatkom detských otázok. **Stav 2026-12-09:** server hotový (#1179), iOS hotové vo vetve `feat/257-kids-rooms-ios`: riadok „Témy pre deti“ v „Čo hráme“, druhá obrazovka s vekom a témami, čas 45/30 s, čakáreň a záver bez poradia, Multiplayer na Úvode ostáva aj s „S deťmi“ (a hra sa predvyplní). Analytika bez zmeny (udalosti nenesú obsah).

Poradie: 1, potom 2 a 3 (dajú sa robiť vedľa seba), potom 4, 5, 6, 8, 9. Krok 7 spolu s krokom 1. Každý krok má vlastnú analytickú udalosť tam, kde pribúda správanie (zapnutie hlasu, odmietnuté povolenie, hlasový Štart).

Animácie sa dajú spraviť nástrojmi od Apple, bez cudzej knižnice (rešerš 2026-12-08 je v odpovedi session, odkazy na prvej stránke `/decide`).

## Čo treba ešte rozhodnúť s founderom

- Hra spolu s deťmi: rozhodnuté 2026-12-09 a postavené (krok 257.9): jeden riadok „Témy pre deti“ vo výbere, témy na ďalšej obrazovke; koniec bez poradia, každý vidí, koľko kto vedel; čas sa predĺži sám (45 s pre 4–6, 30 s starší), hostiteľ ho môže zmeniť; stará verzia appky sa do detskej hry nepridá a vidí výzvu na aktualizáciu.
- Úvod pri veľkom písme: dnes má vlastné rozloženie.
- Súhlas so službami AI: rozhodnuté 2026-12-09, ostáva poznámka pod Štartom.
- Beta: rozhodnuté 2026-12-09, až so všetkým vrátane multiplayeru s deťmi; súčasní hráči nesmú mať horšiu skúsenosť. Vynútená aktualizácia sa zapne najskôr po vydaní novej verzie v App Store.
- Nedorobky po krokoch: živé tlačidlá v ovládaní hry spolu, zvýraznenie možnosti počas rozpoznávania, hlasitosť a hlasový Štart treba overiť na telefóne.
- **Stav 2026-12-09:** všetkých deväť krokov je zlúčených v hlavnej vetve a server je nasadený. Ostáva overiť na telefóne: hlasový Štart, hlasitosť, odovzdanie mikrofónu. Beta na pokyn foundera; číslo buildu musí byť aspoň 97 (prepínač `room_kids_min_build`).

## Riziká pre hráčov

- Hlasový Štart znamená mikrofón zapnutý už na Úvode (značka mikrofónu, batéria, omylom spustená hra).
- Bez pásu nesmie ostať hráč bez vysvetlenia, keď povely nejdú (vypnuté, zakázaný mikrofón, vyčerpaný limit hlasu).
- V hluku sa môže stať, že appka ticho nespozná; poistkou je ťuknutie na „Počúvam“ a časový limit.
- Zoznam miest, ktoré sa pri prestavbe nesmú rozbiť: [`docs/design/redesign-194-critical-spots.md`](../design/redesign-194-critical-spots.md).

## Founder decisions 2026-12-10 after beta 97

Po testovaní bety 1.4 (build 97) a výbere zo živých návrhov:

1. **„Čas patrí otázke.“** Odpočet odpovede už nie je na tlačidle Odpovedz. Je to tenká čiara na spodnom okraji karty s otázkou, ktorá sa zmenšuje sprava doľava (plná na začiatku času na odpoveď, prázdna pri nule), v každej hre pre jedného (hlas, písanie, tichý kvíz, výber z možností). Tlačidlá ukazujú len hlas, bez čísla a bez výplne. Nahrádza „N s“ pod slovom na živom tlačidle aj tichý riadok `QuestionCountdownLine`. Bez času (bez bežiaceho okna) čiara nie je; pauza ju zastaví; Znížený pohyb: čiara sa stále skracuje, ale po sekundách. VoiceOver číta zostávajúce sekundy z čiary, sekundy sa neoznamujú. Multiplayer (`QuestionListenBar`) sa nemení.
2. **Rozpoznanie povelu = len krátke potvrdenie pri zhode.** Postupné vypĺňanie smerom k prahu povelu (stav „recognizing“) je preč z tlačidiel v kvíze aj zo Štartu na Úvode. Pri zhode sa tlačidlo povelu na ≤ 250 ms zaleje mätovou a vráti sa (stav „recognized“). `ListenBar` s `heard:` na potvrdení a konci kola ostáva.
3. **Riadok s časom vždy pri „Na čas“.** Zapnutie „Na čas“ na Úvode vždy vysunie riadok s nastavením času, aj pri vypnutom hlase; tichá hra na čas beží na zvolených sekundách (predtým pevných 5 s výber / 15 s písanie). Podnadpis dlaždice ukazuje „N s na otázku“ aj pri tichej hre; text „Short time per question“ sa už nepoužíva a je zo súboru textov odstránený.
4. **Again lives like the other command buttons.** On the answer confirmation sheet „Znova“ is a living voice button (secondary, violet, on the white sheet): lit while the command window is open, a short mint flash when „znova“ fires, plain when commands are off. The listening bar is gone from that sheet; „didn't catch that“ stays as the quiet note line. The round-end screens keep their bar.
5. **Timed: explanations at the end.** In a Timed game the per-question result shows only the verdict and answers (this already held since #252 and is now pinned by tests: no explanation, source or spoken explanation, no waiting for it). The end-of-round list (`RecapAnswerList`) is where each question opens to its explanation and source; a row falls back to the question's own explanation when the server did not echo one. Untimed, multiplayer and daily challenge unchanged.

## Decision 2026-12-10: answer recording takes the whole button row

Approved mockup "recording r1". While the answer is recorded: one full-width pink surface (stop glyph, "Listening…", live level bars) replaces the Answer button; Next/Type (and MCQ Next) are not drawn, so recording differs from command listening. Only one strip remains: the answer-time line inside the question card. Removed: the `GlowSweepLine` strip (slot kept, invisible) and the open-mic hint line (`QuestionVoiceNote` .answerDidNotCatch / .spelling, which appeared only at recording start and pushed the card). Not built: the mockup's sub-line "tap to end" (new text, no string approved). Room question screen untouched (own `QuestionListenBar`).


## Decisions 2026-12-11: no-answer sheet and Answer on multiple choice

1. **No-answer sheet:** the bottom row is Again (primary) + Next only. Repeat question moved up under the "Nothing heard" heading as a small secondary living voice button (the question card's corner Repeat: 32 pt, violet); its spoken command stays live.
2. **Multiple choice gets Answer.** With voice on, the MCQ footer is Answer + Next like the open question's (shared `QuestionAnswerButton`, no Type: options are tapped). Tap or "answer" starts the recording as on an open question; `offersCommand(.answer)` is true on multiple choice again. Silent quiz: neither. Also neither while the mic is closed for answers (voice used up / off this quiz): there the open question's Answer opens the typed field, which multiple choice does not need. `mcqStatusLine` still shows no think time (the comment claiming so was stale; left as is).

## TODO detail (migrované z TODO.md 2026-12-25)

> - [x] **#257 — Úvod ako nastavenie hry a živé hlasové tlačidlá** (founder 2026-12-08; všetkých deväť krokov zlúčených 2026-12-09, server nasadený, čaká na betu a skúšku na telefóne) — vzhľad rozhodnutý na štyroch stránkach: Úvod z riadkov s dlaždicami „Hlasom“ a „Na čas“, hlasové tlačidlá s orbom pod slovom, ktoré sa plnia pri rozpoznávaní povelu, pás nad tlačidlami v hre preč, úvodné nastavenie z #253 sa ruší— [plán](../issues/issue-257-home-config-and-living-voice-buttons.md) · [živá ukážka](../design/variants/issue-257-living-voice-buttons.html)
