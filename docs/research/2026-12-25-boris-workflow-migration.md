# Prechod na Borisov spôsob práce: návrh a kritický stav nášho nastavenia

Session: 1d · 2026-12-25 · zdroj: [vlákno Borisa Chernyho z 23. 12.](https://x.com/bcherny/status/2135821781680509089), overené voči dokumentácii Claude Code

Borisov postup stojí na jednej veci: prestal riadiť jednotlivé session a riadi len pár projektov, ktoré si prácu delia samy a ozvú sa, keď ho potrebujú. Pre nás je to dosiahnuteľné, ale nie hneď: dnes kvalitu drží to, že session aj ty všetko čítate, a kontroly, ktoré by to mali robiť za vás, sú deravé. Navrhujem päť fáz, prvé dve (opraviť kontroly a pravidlá, presťahovať znalosti do repozitára) sa oplatia, aj keby sme Projects nikdy nezapli.

## Čo Boris hovorí a kde sme my

| Borisov bod | Podstata | U nás dnes | Verdikt |
|---|---|---|---|
| 1. Projects | Pár projektov, veľké zadania, projekt si sám riadi pomocníkov a ozve sa, keď treba | Terminálové session, každú spúšťaš a čítaš ty; 66 pracovných kópií repozitára | <span class="badge bad">chýba</span> hlavný cieľ |
| 2. Všetko v cloude | Nič nebeží na jeho počítači, práca beží aj bez neho | Všetko beží na jednom Macu | <span class="badge warn">čiastočne</span> server, web a dokumenty áno, iOS nie |
| 3. Auto mode | Povolenia rieši druhý Claude | Máme zapnuté, ale strážne pravidlá opisujú hosting, ktorý už nemáme | <span class="badge warn">opraviť</span> |
| 4. Claude si overí prácu sám | Zručnosť „verify“ pri každej časti kódu | Kúsky existujú (simulátor, testy), jednotný vstup nie; časť je vypnutá | <span class="badge bad">chýba</span> najväčší prínos |
| 5. Rutiny | Údržba podľa rozvrhu bez dozoru | Plánované úlohy pre obsah a monitoring máme, údržbu kódu nie | <span class="badge warn">čiastočne</span> koliduje s tvojím „žiadne nočné behy“ |
| 6. Nepredpisovať postup | Cieľ a hotovo, nie kroky | Naše pravidlá predpisujú veľkosť úloh, modely aj počet pomocníkov | <span class="badge bad">opak</span> |
| 7. Nástroje pre Clauda | Rovnaký kontext, aký má človek | Na Macu áno; v cloude sa naše lokálne pripojenia nenačítajú | <span class="badge warn">čiastočne</span> |
| 8. Princípy v repozitári | Produkt, dizajn, bezpečnostné hrozby ako dokumenty v kóde | Nemáme ani jeden; rozhodnutia žijú v súkromnej pamäti agenta | <span class="badge bad">chýba</span> |
| 9. Automatická kontrola a dotiahnutie zmien | Claude kontroluje, opravuje a schvaľuje | Kontrolu máme; opravovanie a schvaľovanie nie | <span class="badge warn">čiastočne</span> |
| 10. Optimalizácia ako stály cieľ | „Drž kontrolu pod 5 minút, lad to každý týždeň“ | iOS kontrola trvá okolo 78 minút a často padá | <span class="badge bad">chýba</span> |
| 11. Vysvetľujúce stránky | Artefakty na pochopenie systému | Robíme bežne | <span class="badge ok">máme</span> |
| 12. Pýtať si viac | Celý systém namiesto kúska | Pravidlá to výslovne zakazujú | <span class="badge bad">opak</span> |

## Čo z vlákna na našom pláne nejde

Overené v dokumentácii, nie odhad.

- **Projects sú v bete a na pláne Ultra sa zapínajú postupne, s čakacou listinou.** Či ich už máš, zistíš len v aplikácii (postup dole).
- **Tag (Claude v Slacku), automatické schvaľovanie a opravovanie zmien ako služba a vlastné stroje ako cloudové prostredie sú len pre plány Team a Enterprise.** Kvôli nim by som plán nemenil: opravovanie zmien robia Projects samy (každú otvorenú zmenu sledujú a opravujú padnuté kontroly aj pripomienky) a kontrolu už máme v GitHube.
- **Cloud je Linux, iOS sa tam nepostaví.** Borisovu vetu „iOS simulator works in the cloud“ dokumentácia nepotvrdzuje. Popísaná cesta: projekt pustí iOS vlákno na našom Macu cez vzdialené ovládanie. To na Macu už beží nepretržite, takže to je pripravené; Mac ale musí byť zapnutý.
- **Cloudové vlákno v projekte vidí len repozitár.** Nenačíta tvoje globálne pravidlá, pamäť agenta (382 poznámok), háčiky, povolenia, strážne pravidlá ani pripojené nástroje z Macu. Projekt má vlastnú pamäť a vlastné inštrukcie (najviac 16 000 znakov).
- **Projects míňajú limit predplatného rýchlejšie** než jedna session (viac vlákien naraz, koordinátor, sledovanie zmien). Vlákna zastavené na limite sa po obnove samy rozbehnú.

## Kritický stav nášho nastavenia

Zoradené od najškodlivejšieho. Všetko som si overil priamo, nie z opisu.

### 1. Kontroly, na ktoré sa nedá spoľahnúť

Toto je hlavná prekážka. „Nečítať každú session“ funguje len vtedy, keď zlú zmenu zastaví stroj.

- **Bezpečnostná kontrola padla 20-krát z posledných 20 behov, aj na hlavnej vetve,** a nič ju nevyžaduje. Padá na zraniteľných knižniciach servera. Nikto si to nevšimol, lebo nič neblokuje.
- **iOS kontrola nie je povinná.** Z posledných 40 behov 18 padlo a 3 boli zrušené; bežný beh trvá okolo 78 minút, najdlhší 135.
- **Kontrola od Clauda prejde aj vtedy, keď nájde chyby.** Povinné sú len dve kontroly (táto a serverová), schválenie nie je potrebné žiadne a správcovská výnimka je zapnutá natrvalo.
- **Nič neopravuje padnuté kontroly samo.** Robí to session, ktorá zmenu otvorila, a tá na to čaká. Preto sa session nedajú pustiť z ruky.

### 2. Riziko úniku tajných kľúčov

- **Repozitár je verejný a v jeho koreni leží záložná kópia súboru s tajnými kľúčmi, ktorú git neignoroval.** Jeden hromadný príkaz na pridanie súborov by ju zverejnil. Hneď som ju lokálne vyradil zo sledovania (vratné, nič som nemazal ani nečítal). Trvalé riešenie: súbor zmazať alebo presunúť mimo repozitára, to nechávam na tvoj pokyn.
- Na verejnom repozitári beží náš vlastný stroj na kontroly (mba). Cudzie zmeny vyžadujú schválenie pred spustením, to je nastavené správne a nesmie sa to uvoľniť.

### 3. Pravidlá si protirečia alebo opisujú svet, ktorý už neexistuje

- **Model:** pravidlá hovoria „session vedie Opus 5.5 na vysokej náročnosti, Fable nikdy ako predvolený“. Skutočné nastavenie: predvolený je Fable na strednej, Opus 5.5 na strednej. Jedno z toho neplatí a agenti sa riadia tým nesprávnym.
- **Strážne pravidlá auto mode chránia Fly,** ktoré sme 2. 12. zrušili. O serveri na Hetzneri v nich nie je nič. Tvrdia tiež, že hlavná vetva nie je chránená a že sa do nej tlačí priamo, čo nie je pravda. Lokálne povolenia stále dovoľujú nasadzovať na Fly a meniť tam tajné kľúče.
- **Hlavná kópia repozitára na Macu bola 62 zmien pozadu za serverom,** takže session, ktoré v nej štartujú, čítali staré pravidlá. Príklad: protirečivé pravidlá o tom, kedy ti dať stránku a kedy sa spýtať v chate, boli na serveri opravené už 17. 12., lokálne nie.
- **Nesprávna adresa produkčného servera** v pravidlách pre iOS aj v slovníku pojmov (stará adresa na Fly).
- **Tri zručnosti, ktoré pravidlá vyžadujú, sú vypnuté** (kontrola zhody rozhrania medzi serverom a appkou, návrat po prestávke, kontrola osvedčených postupov). Úvodný háčik pritom pri každej session pripomína dve veci, ktoré sa nikdy nezaznamenajú ako spravené.
- Drobné pozostatky: súbor vlastníkov kódu odkazuje na priečinky, ktoré neexistujú; kontroly sa stále spúšťajú pre vetvy dávno zrušeného nočného agenta; šesť konfigurákov pre Fly.

### 4. Pravidlá predpisujú agentom, ako majú pracovať

Presný opak Borisových bodov 6 a 12. Spolu asi 15 000 slov inštrukcií, ktoré sa načítajú do každej session, a k tomu index pamäte.

- „Jeden pomocník = jedna malá úloha, nikdy celá funkcia.“
- „Predvolene lacnejší model, silnejší až po zlyhaní.“
- „Najviac traja pomocníci naraz.“ „Po 150 krokoch stop a nový pomocník.“
- Trojstupňový rebrík, kedy smie prísť silnejší model.
- Šetrenie tokenov ako stále obmedzenie (pravidlo z júla, pred prechodom na Ultra 8. 12.).

Tieto pravidlá vznikli z merania (silní pomocníci s celou funkciou míňali asi polovicu tokenov), takže neboli hlúpe. Ale v projekte, ktorý si prácu delí sám, robia z koordinátora úradníka a bránia práve tomu, čo chceš: dať veľké zadanie a odísť.

### 5. Znalosti o produkte sú mimo repozitára

- **382 poznámok, 120 000 slov, len na tomto Macu.** Z toho 17 súborov produktových rozhodnutí a 111 tvojich pripomienok k tomu, ako veci majú byť.
- **Záloha pamäte je zo 4. 11.,** chýba v nej 80 poznámok. Pravidlo „po väčších zmenách zálohuj“ sa nedodržiava.
- **Dokument o produkte, o dizajne ani o bezpečnostných hrozbách neexistuje.** Prehľad produktových zadaní sa naposledy menil 14. 10. a má jednu položku.
- Dôsledok: cloudové vlákno by nevedelo nič z toho, čo si za tri mesiace rozhodol. Nevedelo by ani, že nechceš tvrdý paywall alebo že otázky nesmú prezrádzať dej.

### 6. Stopy po ručnom riadení session

- 66 pracovných kópií repozitára, 38 GB; 37 z nich patrí k dávno zlúčeným zmenám.
- 662 lokálnych vetiev, 30 otvorených zmien, najstaršia z marca.
- Zoznam úloh má 102 položiek „rozpracované“ a 13 000 slov. Pravidlo „na začiatku session skontroluj rozpracované“ sa tým stalo nesplniteľné.
- 146 odovzdávacích dokumentov (posledný z 22. 11.) a 302 HTML stránok.

### 7. Žiadne „over si to sám“ a žiadna príprava na cloud

- Zručnosť „verify“ neexistuje nikde. Pre generovanie otázok a web nie je žiadne overenie od začiatku do konca.
- Neexistuje prípravný skript pre cloud. Dobrá správa: serverové testy tajné kľúče nepotrebujú, takže v cloude pobežia po malej príprave (databáza, Redis, závislosti).
- Nastavenia, na ktorých session dnes stoja (povolenia, strážne pravidlá, výstupný štýl), sú len v nesledovanom súbore na tomto Macu.

## Ako by som prešiel

Poradie je dôležité: každá fáza robí ďalšiu bezpečnou. Rozsah uvádzam v krokoch agenta, nie v čase.

### Fáza 0: over si prístup (ty, pár klikov)

1. Otvor aplikáciu **Claude** na Macu.
2. Hore prepni na kartu **Code**.
3. V ľavom paneli hľadaj **Projects** a tlačidlo **New project**.
4. Ak tam je, napíš mi „Projects mám“. Ak nie, hľadaj ponuku zapísať sa na čakaciu listinu a napíš mi „Projects nemám“.

Fázy 1 a 2 robím v oboch prípadoch.

### Fáza 1: opraviť kontroly a pravidlá (asi 6 malých zmien)

- Bezpečnostnú kontrolu dostať na zeleno a spraviť povinnou.
- iOS kontrolu skrátiť a stabilizovať, až potom spraviť povinnou. Dovtedy by blokovala všetko.
- Kontrola od Clauda: nález znamená neprejsť.
- Pravidlá: vyhodiť Fly, opraviť adresu servera, prepísať strážne pravidlá na Hetzner, jedno pravidlo o stránkach namiesto štyroch, zapnúť alebo vyškrtnúť vypnuté zručnosti.
- Upratať: staré pracovné kópie, vetvy, otvorené zmeny od marca, zoznam úloh skrátiť na to, čo naozaj beží.

### Fáza 2: presťahovať znalosti do repozitára (asi 4 zmeny)

- **Tri dokumenty podľa Borisa:** produkt (čo Trubbo je a nie je, tvoje trvalé rozhodnutia), dizajn (spojiť dnešné vizuálne a textové pravidlá), bezpečnosť (čo chránime: platby, účty, produkčné dáta, tajné kľúče; čo je nám jedno). Vzniknú destiláciou pamäte, ty ich schváliš.
- **Zručnosť „verify“ pri každej časti:** server (spustiť a zavolať), iOS (simulátor, existujúce scenáre), otázky (prejsť celou cestou po kontrolu faktov), web (postaviť a pozrieť).
- **Prípravný skript pre cloud.**
- Pamäť agenta ostane na osobné preferencie a pracovné poznámky; záloha sa zautomatizuje.

### Fáza 3: jeden projekt „Trubbo“

- Krátke inštrukcie (cieľ produktu, odkaz na tri dokumenty, kedy sa ťa pýtať).
- Server, web, otázky a dokumenty bežia v cloude. iOS a generovanie z predplatného bežia ako vlákno na Macu.
- Začať jednou malou skutočnou úlohou, potom jednou veľkou. Až potom ďalšie.
- **Čo čítaš ty:** len prehľad projektu, konkrétne skupiny „čaká na teba“ a „pripravené na posúdenie“. Priebeh vlákien nie.
- Dočasný projekt na jednu väčšiu vec (napríklad ďalšia verzia do App Store) až keď hlavný funguje.

### Fáza 4: údržbové rutiny

Kandidáti: nestabilné iOS testy, čas iOS kontroly ako stály cieľ, zraniteľné knižnice, mŕtvy kód, zastarané pravidlá a dokumenty, upratovanie vetiev. Každá končí zmenou na schválenie, nikdy zásahom do produkcie.

### Fáza 5: zväčšiť zadania

Až keď fázy 1 až 3 držia: namiesto „oprav túto chybu“ zadanie „sleduj pripomienky testerov, každú oprav a over“.

## Čo nepreberať a nerobiť

- **Neprestať čítať skôr, než budú opravené kontroly.** Dnes by to znamenalo, že chyby prejdú až k testerom.
- **Neprechádzať na vyšší plán kvôli Tagu a automatickému schvaľovaniu.** Jeden človek bez Slacku z toho nemá nič, čo by Projects nepokryli.
- **Nesťahovať iOS do cloudu.** Ostáva na Macu ako vlákno projektu.
- **Nedávať produkčné kľúče do cloudového prostredia.** Naše strážne pravidlá sa tam nenačítajú a premenné prostredia vidí každý, kto ho používa. Nasadenie ostáva cez existujúci postup v GitHube.
- **Nepreberať „nepoužívam oddelených overovateľov“ pre otázky.** Boris hovorí o kóde. Nezávislá kontrola faktov je tvoje rozhodnutie o kvalite a ostáva.
- **Nerušiť stránky s produktovými rozhodnutiami.** Aj Boris chce byť pri kľúčových rozhodnutiach. Má ich byť menej a na jednom mieste.
- **Nepúšťať rutiny, ktoré menia správanie appky alebo míňajú platené služby.** Rutiny majú predvolene zapnuté všetky pripojené služby vrátane zápisu.
- **Nemigrovať naraz.** Starý spôsob beží, kým nový neprejde jednou veľkou úlohou.
- **Nedržať dva systémy natrvalo.** Keď projekt funguje, odovzdávacie dokumenty, rituál so zoznamom úloh a ručné pracovné kópie končia.

## Čo potrebujem od teba

Odpovedz komentárom pri danom bode.

1. **Prístup k Projects:** výsledok z fázy 0.
2. **Fázy 1 a 2 hneď?** Odporúčam áno, nezávisia od Projects.
3. **Uvoľniť pravidlá o riadení agentov** (veľkosť úloh, modely, počet pomocníkov, šetrenie tokenov)? Odporúčam nahradiť jedným: cieľ, čo znamená hotovo, a zastavenie pri 85 až 90 % limitu. Cena: limit sa bude míňať rýchlejšie.
4. **Ktorý model vedie session?** Pravidlo hovorí Opus 5.5, nastavený je Fable. Povedz, čo platí, a druhé opravím.
5. **Údržbové rutiny bez dozoru?** Je to výnimka z tvojho „žiadne nočné behy“. Odporúčam povoliť len údržbu, ktorá končí zmenou na schválenie.
6. **Záložná kópia tajných kľúčov v repozitári:** zmazať, alebo presunúť mimo?
