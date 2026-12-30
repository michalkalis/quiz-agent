# TODO

Čo sa práve robí, čo čaká na teba a čo príde neskôr. Spravuje sa cez `/todo`. Jeden riadok na položku, najviac asi 40 slov; podrobnosti patria do issue súboru.

**Značky:** `[~]` = niekto na tom teraz robí alebo je to najbližší krok bežiacej práce · `[ ]` = čaká alebo je na neskôr · `[x]` = hotové.

Čísla pokračujú v rade `docs/issues/issue-NN-*.md` ([prehľad všetkých](../issues/INDEX.md)). Podrobnosti položiek bez issue súboru: [`TODO-details.md`](TODO-details.md). Staršie hotové: [archív 2026-12-25](../archive/todo/TODO-done-archive-2026-12-25.md), [archív 2026-08-26](../archive/todo/TODO-done-archive-2026-08-26.md).

## Robí sa a je na rade

- [~] **#266 — Práca cez Projects**: fázy 1 a 2 hotové (pravidlá uvoľnené, prísna brána len pre App Store, repozitár upratený, princípy produktu, dizajnu a bezpečnosti schválené a v repozitári, overovacie zručnosti a príprava cloudu). Ostáva založiť projekt „Trubbo“, vyskúšať ho na malej a veľkej úlohe a zaviesť údržbové rutiny. [plán](../issues/issue-266-projects-workflow.md)
- [~] **#268 — Hĺbková analytika**: prehľad cesty hráča od prvého otvorenia po nákup je hotový. Ostáva rozhodnúť, čo zmeniť v prvom kvíze nového hráča, a pravidelné obnovovanie. [plán](../issues/issue-268-deep-analytics.md)
- [~] **#267 — Zvukové otázky**: server je v produkcii a zapnutý, tlačidlo v appke zlúčené. V produkcii je len pre betu 18 otázok (z toho 3 pesničkové), aj po slovensky a česky. Zoznam autorov zvukov je v nastaveniach appky. Ostáva nasadiť jeho serverovú časť, asi 5 ďalších zvukov a skúška v bete. [plán](../issues/issue-267-sound-questions.md)
- [~] **#263 — Pripomienky z bety 2026-12-14**: všetko z decembra je v App Store. Ostáva zlúčiť nahrávanie počas čítania (PR #1261), vyhodnotiť z neho povely počas čítania a povely potichu. [plán](../issues/issue-263-beta-feedback-2026-12-14.md)
- [~] **#265 — Verzia 1.4 do App Store**: 1.4 aj 1.5 sú vonku, príspevky schválené a zverejnené. Do 28. 12. sledovať pády, recenzie a nákupy; opraviť znenie 91 zadržaných detských otázok; prefotiť obrázky vlastných stránok v obchode. [plán](../issues/issue-265-app-store-1-4-release.md)
- [~] **#241 — Vianoce 2026**: novoročné otázky majú prednosť do 6. 1., potom skončí sama. Po 6. 1. zavrieť. [plán](../issues/issue-241-christmas-2026.md)
- [~] **#261 — Priame, jednoduché otázky**: v hre je prepísaných 394 + 677 + [2 652 otázok](../testing/runs/direct-apply-2026-12-29/README.md) a 12 zvukových, pravidlo „priamo, bez ozdôb“ je nasadené aj v automatickom písaní. Z App Store je stiahnutých 13 otázok s rozporom vo faktoch. Ostáva: 369 ďalších, ktoré kontrolou neprešli, a asi 370 zadržaných od decembra. [plán](../issues/issue-261-plain-direct-questions.md)
- [~] **#238 — Brány kvality otázok**: brány bežia, 300 stiahnutých otázok je späť v hre. Ostáva nový preklad 37 prekladov a jazyková oprava 89 slovenských a českých otázok. [plán](../issues/issue-238-question-qa-gates.md)
- [~] **#210 — Marketing na sociálnych sieťach**: od 22. 12. nič nevychádzalo; prvá várka „Uhádni zvuk“ (12 videí bez natáčania) čaká na tvoje schválenie. Potom A/B test 3D opičky „Rozcuchaná v plyši“ proti dnešnej na sieťach (PR #1309), appka a web sa do výsledku nemenia. [plán](../issues/issue-210-social-marketing.md)
- [~] **#220 — App Store marketing (ASO)**: do 12. 1. zodpovedať „nie“ na dve nové otázky Apple k veku (randenie, zdieľanie polohy). Potom ukážkové video a druhá kategória Hry › Kvízy. [plán](../issues/issue-220-app-store-marketing.md)
- [~] **#240 — Kvalita appky z predplatného**: ostáva nasadenie odolné voči výpadku spojenia (PR #1090), robot hráč pre hlas. Kontrola na malom telefóne a s dlhými textami hotová 12-28. Kontrast a rast písma otvoríme s tebou neskôr. [plán](../issues/issue-240-quality-program-from-subscription.md)
- [~] **#258 — Porovnanie rozpoznávania odpovedí OpenAI a ElevenLabs v bete**: hotové a tebou schválené (texty 30 dní). Treba zapnúť na serveri a pri asi 1 000 odpovediach vyhodnotiť. [plán](../issues/issue-258-stt-shadow-comparison.md)

## Čaká na teba

- [ ] **Projekt „Trubbo“ a strážne pravidlá** (#266 — Práca cez Projects): založ cloudové prostredie a projekt podľa otvorenej stránky s postupom. V session s Claudom spusti `/auto-mode-setup`, aby strážne pravidlá opisovali dnešný hosting.
- [ ] **Jazda v aute s betou** (#263 — pripomienky z bety): zapni „Record during read-out“, zahraj dva kvízy a skús povely aj počas čítania. Sleduj, či nenaskočí hovor, či sa zastaví hudba a či sa nestráca začiatok odpovede. [plán](../issues/issue-263-beta-feedback-2026-12-14.md)
- [ ] **Telefonát uprostred otázky** (#67 — prerušenie zvuku): počas otázky si nechaj zavolať, zlož a pozri, či kvíz pokračuje a mikrofón počúva. [plán](../issues/issue-67-audio-interruption-and-barge-in.md)
- [ ] **Skúška nákupov** (#217 — verejné vydanie v App Store): v bete kúp balík otázok a vlastný balík (nič sa neplatí), zmaž appku, nainštaluj ju znova, prihlás sa a over, že všetko ostalo. Kroky sú v 217.10. [plán](../issues/issue-217-app-store-launch.md)
- [ ] **Limit len na hlas** (#256 — odlíšenie od asistentov): v bete zapnutý. Zahraj pár kôl hlasom aj bez hlasu, skús hru spolu na dvoch telefónoch a povedz, či ho zapnúť všetkým. [plán](../issues/issue-256-differentiation-from-assistants.md)
- [ ] **Hra spolu počas hovoru** (#230 — hra spolu na diaľku): zavolaj niekomu mimo domu cez WhatsApp, pošli mu odkaz a zahrajte si. Povedz, či počul otázku a či nebola ozvena. [plán](../issues/issue-230-together-remote.md)
- [ ] **Ukrajinčina** (#231): v bete zapnutá, v App Store vypnutá. Daj ju prejsť rodenému hovorcovi v bete a pošli pripomienky; podľa nich pôjde do App Store aj na web (PR #859). [plán](../issues/issue-231-ukrainian.md)
- [ ] **92 anglických otázok** (#261 — priame otázky): môžem pustiť späť 92 anglických, ktorým kontrola faktov dala istotu pod 90 % bez konkrétnej chyby? [plán](../issues/issue-261-plain-direct-questions.md)
- [ ] **Podmienky používania: 150 otázok zadarmo** (#220 — App Store marketing): úvod webu je opravený (PR #1385), podmienky stále uvádzajú 30 mesačne. Právny text, treba tvoje „áno“. V PR #1308 ostáva už len návrh tlačidla po ukážkovej otázke. [plán](../issues/issue-220-app-store-marketing.md)
- [ ] **Prví testeri mimo rodiny** (#215): schváľ alebo uprav texty na oslovenie organizátorov kvízov a vyber 1 až 2 skupiny na Facebooku. [texty](https://claude.ai/artifact/9TMMNNpifxSEUK12HCu1Bh) · [plán](../issues/issue-215-superfan-testers.md)
- [ ] **Štítok pri nastaveniach** (#252 — ukrajinčina a nastavenia na Úvode): chceš ho ešte? Úvod sa odvtedy prerobil, odporúčam vynechať. Ostatné z tejto úlohy je v App Store. [plán](../issues/issue-252-uk-feedback-home-labels.md)
- [ ] **Drobnosti v účtoch**: v Upstash zmaž starú databázu Redis (už ju nič nepoužíva) a v Gmaile si nastav podpis s opičkou. [detail](TODO-details.md)

## Čaká na dátum alebo na Apple

- [ ] **6. 1.: týždenné čerstvé otázky** (#202): 23. 12. beh nič neschválil, lebo decembrový strop kontroly faktov 10 USD je minutý, a slovenčina spadla na filtri modelu. V januári overiť, že prešiel. [plán](../issues/issue-202-weekly-fresh-entertainment-job.md)
- [ ] **12. 1.: denný kvíz na webe** (#220 — App Store marketing, krok 220.15): naživo od 29. 12. aj s hodnotením otázok. Pozrieť, koľko ľudí dohrá (cieľ 60 %) a ktoré otázky sa nepáčili. Do 1. 2. 2027 doplniť ďalšie dni. Oslovovanie médií je odložené, kým ho neotvorí founder. [plán](../issues/issue-220-app-store-marketing.md)
- [ ] **Do 31. 1.: výmena extra kategórií** (#242): bežia Harry Potter, filmy, videohry, Vianoce aj trendové kategórie. Pripraviť ďalšiu výmenu a po nej vyhodnotiť, koľko sa hrajú. [plán](../issues/issue-242-extra-categories-rotation.md)
- [ ] **Koniec januára: hudobné kolo** (#246 — hádanie pesničiek): zopakovať prieskum a pozrieť, či Honk! udržal svoj režim. Dovtedy nič. [rešerš](../research/song-clip-quiz-2026-11-22.md)
- [ ] **Január: vyhodnotiť prehľad hráča** (#213 — Prehľad hráča a Profil): koľko ľudí otvorilo a zdieľalo prvý mesačný prehľad. Všetko ostatné je hotové. [plán](../issues/issue-213-player-recap-profile.md)
- [ ] **Január: vyhodnotiť hru spolu** (#212 — hra v jednej miestnosti): koľko hier, hostí a nových hráčov. Hra je zapnutá aj v App Store. [plán](../issues/issue-212-multiplayer-same-room.md)
- [ ] **Apple: povolenie pre CarPlay** (#97): žiadosť podaná 15. 10., čaká sa na e-mail na hello@missinghue.com. Appka pre auto je v kóde hotová a vypnutá. [plán](../issues/issue-97-carplay-support.md)
- [ ] **Máj 2027: stránky s otázkami na webe** (#223): vyhodnotiť, koľko stiahnutí priniesli. Stránky v troch jazykoch sú naživo. [plán](../issues/issue-223-question-topic-pages.md)
- [ ] **Do októbra 2027: mazanie nahrávok** (#197 — nahrávky z auta): sľúbené automatické mazanie po 12 mesiacoch ešte neexistuje. Označovanie a prehrávanie nahrávok prevzala #262 (testovanie hlasu z nahrávok). [plán](../issues/issue-197-voice-replay-corpus.md)

## Neskôr

### Hra a appka

- [~] **#228 — Vlastný balík vždy plný**: prehĺbenie témy a doplnenie z knižnice sú v kóde, ale vypnuté. Skúška na piatich témach (26. 12., predplatné) ich ani raz nepotrebovala. Vyradené otázky sa už nevracajú (228.9, nasadené 27. 12.). Skutočných objednávok je na vyhodnotenie primálo (6), znova pri 20. Ostáva lepší model na kontrolu odpovedateľnosti. [plán](../issues/issue-228-custom-pack-always-full.md)
- [ ] **#227 — Trubbo Max**: 119,99 € mesačne, 20 vlastných balíkov, robiť po #228 (balík vždy plný). Plán hotový, nezačaté. [plán](../issues/issue-227-trubbo-max.md)
- [ ] **Vlastný balík: „spokojný / upraviť zadanie“** po prvej otázke, vrátane vrátenia peňazí. Prieskum, nadväzuje na #182 — hrať hneď po prvej otázke. [plán](../issues/issue-182-incremental-pack-play.md)
- [x] **#117 — Hlasové „štart“ spustí balík, na ktorý sa pozeráš**: hotové 12-28, ide do ďalšej verzie. [plán](../issues/issue-117-voice-start-pack-context.md)
- [ ] **#245 — Siri veta pre každý režim**: napríklad „Hey Siri, denná výzva v Trubbo“. [rešerš](../research/song-clip-quiz-2026-11-22.md)
- [ ] **#244 — Rýchle nápovedy**: čoraz ľahšie nápovedy, kto uhádne skôr, má viac bodov. [rešerš](../research/song-clip-quiz-2026-11-22.md)
- [ ] **#247 — Živý kvíz s tebou na streame**: diváci sa pripoja QR kódom. [rešerš](../research/live-hosted-stream-quiz-2026-11-25.md)
- [ ] **#183 — Hudobné otázky**: čistá cesta je vlastná hudba z AI, výber A/B/C je na tebe. [plán](../issues/issue-183-music-questions-post-launch.md)
- [ ] **Nápady na denný návrat**: widget s otázkou dňa, odpoveď ešte počas čítania, hlasová nápoveď, liga s kamarátmi, „X % hráčov“ v bežných kolách. [rešerš](../research/daily-return-rewards-2026-11-22.md)
- [ ] **Rozohrané kolo na Úvode**: ponúknuť „pokračuj“ v nedohranom kvíze. [detail](TODO-details.md)
- [ ] **Preklad otázky na obrazovke**: menší text v druhom jazyku pod otázkou. Zatiaľ neriešiť. [plán](../issues/issue-260-tester-feedback-2026-12-13.md)
- [ ] **Kresby priamo v otázkach**: malá vlastná kresba pri otázke alebo kategórii, najprv náhľad. [detail](TODO-details.md)
- [ ] **Animácia po „Štart“**: natívne vysunutie kvízu cez celú obrazovku (#251 — TF test 2026-11-27, krok 251.5). [plán](../issues/issue-251-tf-feedback-2026-11-27.md)
- [ ] **#219 — Live Activity**: číslo otázky a skóre na zamknutej obrazovke. Odložené 4. 11. [plán](../issues/issue-219-siri-live-activity.md)
- [ ] **#191 — Hranie na pozadí**: zamknutý displej alebo navigácia navrchu. Prvý krok je skúška na telefóne. [plán](../issues/issue-191-background-play.md)
- [ ] **iPad**: vrátiť podporu, prejsť rozloženie, obrázky do obchodu. [detail](TODO-details.md)
- [ ] **Skladací iPhone**: overiť, že appka beží aj rozložená, keď bude na čom. [detail](TODO-details.md)

### Hlas

- [ ] **#262 — Samostatné testovanie hlasu z nahrávok bety**: koniec nahrávania sa už skúša na reálnych nahrávkach. Ďalej viac údajov k nahrávke, povely, označovanie a pravidelný beh pred vydaním. [plán](../issues/issue-262-voice-self-testing.md)
- [ ] **Prerušenie čítania hlasom** (#67, časť B): až podľa skúseností z auta. [plán](../issues/issue-67-audio-interruption-and-barge-in.md)
- [ ] **#186 — Stabilizácia stavov kvízu**: kroky 1 a 2 v App Store, kroky 3 a 4 neskôr. [plán](../issues/issue-186-quiz-state-robustness.md)
- [ ] **Chyby rozpoznania hlasu z bety ako trvalé testy**: zle prepísané odpovede zoskupiť a z každej skupiny spraviť test, ktorý beží znova. Zatiaľ nie, hráčov je málo; vrátiť sa, keď pribudnú. Nadväzuje na #262 (testovanie hlasu z nahrávok). [podnet](https://nyc.aitinkerers.org/talks/rsvp_GDk7NRFRJA4)
- [ ] **#121 — Blikanie lišty povelov po spustení**: hlásené v júli, lišta sa odvtedy prerobila, treba overiť. [plán](../issues/issue-121-voice-hud-flicker-cold-launch.md)
- [ ] **#124 — Appka na Úvode sama zvýši hlasitosť**: hlásené v júli, zvuk sa odvtedy prerobil, treba overiť. [plán](../issues/issue-124-home-auto-volume-raise.md)

### Otázky

- [ ] **Vydrží rozhodca námietku?** Najprv posúdiť, či to pre Trubbo dáva zmysel: kde hráč alebo druhý model môže namietať (sporná odpoveď, kontrola faktov) a či správny verdikt po námietke vydrží. Až potom prípadný test. [podnet](https://www.theguardian.com/science/2026/dec/24/doctors-ai-abandon-medical-advice-patients)
- [ ] **#259 — Krátke možnosti pri otázkach s výberom**: najviac asi 40 znakov, 15 starých otázok prepísať. [plán](../issues/issue-259-short-mcq-options.md)
- [ ] **#168 — Preklady slovenčiny a češtiny**: korpus preložený a naživo. Ostáva prestať prekladať za behu, keď uložený preklad zastará. [plán](../issues/issue-168-batch-translation-pipeline-sk-cs.md)
- [ ] **#170 — Riadenie tém proti duplicitám**: pripravené a vypnuté, zapnúť len ak budú duplicity znova problém. [plán](../issues/issue-170-question-dedup-coverage-steering.md)
- [ ] **Učiaca sa výroba otázok**: z hodnotení zistiť, prečo otázka funguje, a vrátiť to do výroby. [detail](TODO-details.md)
- [ ] **#135 — Pripomienky k výrobe otázok, 2. kolo**: ostáva porovnanie dvoch postupov, náklady a vyčistenie ukážok (T8 až T10). [plán](../issues/issue-135-gen-pipeline-founder-feedback-round-2.md)
- [ ] **#63 — Kontrola starých otázok**: 164 čakajúcich otázok z júla je len v lokálnej databáze, prejsť alebo zahodiť. [plán](../issues/issue-63-question-quality-review.md)
- [ ] **Generovanie z kreditu Claude cloud sessions**: overiť, či kredit platí, a skúsiť 10 otázok. [detail](TODO-details.md)
- [ ] **Archivácia otázok po dátume platnosti** (#167 — zábava z nedávneho diania): dnes sa len nepodávajú. [plán](../issues/issue-167-entertainment-recent-events-questions.md)
- [ ] **Miernejšie duplicity pre zábavu** (#167 — zábava z nedávneho diania). [plán](../issues/issue-167-entertainment-recent-events-questions.md)
- [ ] **Kvízové podcasty ako inšpirácia**: 377 tém a formáty kôl sú pripravené. [rešerš](../research/podcast-quiz-extraction-2026-09-03.md) · [detail](TODO-details.md)
- [ ] **Zdroje pri logických hádankách**: dnes nemajú odkaz na zdroj. [detail](TODO-details.md)

### Technika a náklady

- [ ] **#221 — Technická modernizácia**: Sentry, Python 3.13, serverové knižnice a Xcode hotové. Ostáva `@Observable`, Redis 8 a openai 3. [plán](../issues/issue-221-tech-modernization.md)
- [ ] **#196 — AI volania priamo cez Anthropic**: živá hra beží na Haiku. Ostáva porovnať kontrolórov otázok a zrušiť OpenRouter, keď ho nič nepoužíva. [plán](../issues/issue-196-anthropic-consolidation.md)
- [ ] **#188 — Jednotný design systém**: hotový, ostáva vyčistiť 94 starých hodnôt v kóde cez náhľad pred a po (B2). [plán](../issues/issue-188-design-system.md)
- [ ] **#254 — Vzhľad, ktorý nepôsobí ako z AI**: web, videá a kresby hotové. Ostáva prejsť appku proti pravidlám a čitateľnosť pri priehľadnosti iOS 27. [plán](../issues/issue-254-design-not-ai-looking.md)
- [ ] **#114 — Upratanie kódu Účtu a Plus**: plán hotový, dve session. [plán](../issues/issue-114-mvvm-conformance-account-paywall.md)
- [ ] **#116 — Rozdeliť zvukovú službu na päť častí**: plán z júla treba pred prácou obnoviť. [plán](../issues/issue-116-audioservice-split.md)
- [ ] **#118 — Zvyšky po rozdelení kvízovej logiky**: nízka priorita. [plán](../issues/issue-118-facade-residuals-error-owner-quizstate-file.md)
- [ ] **#152 — Drobné nálezy z auditu architektúry**: 33 nálezov z augusta, najprv overiť, ktoré ešte platia. [plán](../issues/issue-152-arch-review-small-findings.md)
- [ ] **#143 — Lacnejšia výroba vlastného balíka**: jediná zmeraná objednávka stála 1,65 USD, chýba rozpad podľa krokov. [plán](../issues/issue-143-pack-cogs-reduction.md)
- [ ] **Nestabilné testy appky RS-07 a RS-17**: po #264 (spoľahlivejšia kontrola) boli tri behy zelené, overiť a zavrieť. [detail](TODO-details.md)
- [ ] **Drobné resty z #185 — test v aute**: test dlhého výsledku RS, rozdeliť `SettingsView.swift`, zastarané komentáre. [detail](TODO-details.md)
- [ ] **Zmazať skúšobnú stránku schránky** trubbo.app/clip-test.html (#232 — zdieľanie kvízu odkazom, krok 232.0). [plán](../issues/issue-232-referral-and-pack-sharing.md)
- [ ] **Zosúladiť dokumenty so skutočnosťou**: README oboch serverov ešte opisujú Fly a ChromaDB. [detail](TODO-details.md)

## Hotové za posledný mesiac

- [x] 2026-12-28 **Zmiešaná hra s polovicou ľahkých** (#266 — Práca cez Projects): server nasadený 25. 12., pribudlo 736 schválených otázok (en, sk, cs), väčšina ľahké, aj o svetoznámych svetoch. [záznam](../testing/runs/fun-topup-2026-12-28/PROGRESS.md)
- [x] 2026-12-27 **Záložný hlas zrušený** (rozhodnutie zakladateľa: žiadna nová služba, záloha k ElevenLabs nie je potrebná). OpenAI ho vypína 6. 1. 2027. Keď ElevenLabs neodpovie, otázka ostane na obrazovke bez čítania. Nasadené 2026-12-27.
- [x] 2026-12-20 **#236 — Sekcia „S deťmi“** naživo aj v App Store. [plán](../issues/issue-236-family-section.md)
- [x] 2026-12-19 **#264 — Kratšia a spoľahlivá kontrola iOS appky**. [plán](../issues/issue-264-ios-check-faster-reliable.md)
- [x] 2026-12-14 **#260 — Pripomienky testerov**: potvrdenie, koniec nahrávania, vysvetlenie vždy. [plán](../issues/issue-260-tester-feedback-2026-12-13.md)
- [x] 2026-12-09 **#257 — Úvod ako nastavenie hry a živé hlasové tlačidlá**. [plán](../issues/issue-257-home-config-and-living-voice-buttons.md)
- [x] 2026-12-09 **#255 — Hráči môžu nahlásiť problém s otázkou**. [plán](../issues/issue-255-question-report-for-players.md)
- [x] 2026-12-08 **#253 — Čas v rýchlej hre**; úvodné nastavenie nahradil nový Úvod (#257). [plán](../issues/issue-253-start-setup-and-quick-timing.md)
- [x] 2026-12-05 **#229 — Kontrola vyhľadávania otázok a duplicít**, opravy nasadené. [plán](../issues/issue-229-vector-search-dedup-audit.md)
- [x] 2026-12-02 **#222 — Presun servera na Hetzner**, Fly zrušené. [plán](../issues/issue-222-hetzner-migration.md)
- [x] 2026-12-01 **#251 — Pripomienky k 1.3**. [plán](../issues/issue-251-tf-feedback-2026-11-27.md)
- [x] 2026-11-27 **#249 — Hra spolu a zdieľanie: poznámky z testu**. [plán](../issues/issue-249-together-feedback-2026-11-26.md)
- [x] 2026-11-26 **#248 — Výsledok otázky a koniec kvízu**, odmena podľa skóre. [plán](../issues/issue-248-result-and-round-end-cleanup.md)
- [x] 2026-11-26 **#250 — Výsledok: prehľadnosť a vysvetlenie nahlas**. [plán](../issues/issue-250-result-readability-and-explanation-voice.md)
- [x] 2026-11-25 **#243 — Hlasová navigácia, potvrdenie, výsledky**. [plán](../issues/issue-243-tf-feedback-2026-11-23.md)
