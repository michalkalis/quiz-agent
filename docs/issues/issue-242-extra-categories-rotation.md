# #242 — Extra kategórie zadarmo na striedačku

**Triage:** enhancement · waiting
**Status:** 2026-12-25: bežia Harry Potter, filmy, videohry, Vianoce aj trendové kategórie. Pripraviť ďalšiu výmenu a po nej vyhodnotiť, koľko sa hrajú. Predošlé označenie: enhancement · ready-for-agent · Staršie: plán (2026-11-22)
**Session:** quiz-agent-fd · 2026-11-22

## Cieľ

K siedmim stálym kategóriám pribudnú nové tematické kategórie. Sú zadarmo a pravidelne sa obmieňajú, takže hráč má dôvod pozrieť sa, čo je nové. Nič sa nepredáva a nič sa nezamyká.

Rešerš: [paid-extra-categories-2026-11-22.md](../research/paid-extra-categories-2026-11-22.md) (34 769 vstupov).

## Rozhodnutia foundera (2026-11-22)

- Platené kategórie zatiaľ nie: „zatial nepridavat platene. uz je toho vela na platenie“.
- „pridajme nove kategorie, mozme ich obmienat pravidelne.“
- Prvá vlna tém: desaťročia a hudba, deti a rodina, Slovensko a Česko, fanúšikovské svety pod naším opisným názvom (Čarodejnícka škola, superhrdinovia), subkultúry a scény. Sviatky nie (rieši ich #241 — Vianoce 2026: otázky a príspevky).

## Čo z rešerše platí aj bez predaja

- Opakovanie otázok je tretia najčastejšia sťažnosť na obsah (330). Kategória sa ukáže až s plnou zásobou a po vyčerpaní sa hráčovi povie, že je prejdená, namiesto opakovania.
- Slabá kvalita kategórie škodí viac ako jej absencia (445 sťažností). Rovnaké brány kvality ako pri bežných otázkach, žiadna skratka.
- Názvy značiek v názve kategórie sú riziko pri Apple. Všeobecný vejár používa opisné názvy; značky ostávajú len v rodinnej sekcii, kde ich founder schválil ako holý text.

## Ako to funguje dnes

- Sedem kategórií je napevno v appke aj na serveri; server appke zoznam neposiela. Staré buildy novú kategóriu vo výbere neponúknu.
- „Všetky kategórie“ je prázdny zoznam a výber otázok vtedy kategóriu nefiltruje vôbec. Otázka s novou kategóriou by sa teda bez ďalšieho zásahu dostala do miešaného kvízu všetkých buildov, do dennej výzvy, na web, do zdieľaných kvízov a do štatistík hráča.
- Otázka nesie kategóriu ako voľný text a výber otázok filtruje podľa hocijakého identifikátora, takže server novú kategóriu zvládne bez zmeny výberu.
- Rodinná sekcia (#236 — Rodinná sekcia „S deťmi“) má katalóg tém na serveri, appka si ho stiahne a ukáže len témy s plnou zásobou. Od ostatných otázok ju však oddeľuje vekové pásmo, nie kľúč témy. Tento plán preberá katalóg, oddelenie si musí postaviť sám.

## Technický smer (s dôvodom)

1. **Katalóg na serveri, vzor rodinnej sekcie.** Kategória = kľúč s predponou `extra-`, názov v sk/cs/en, voliteľný dátum od a do. Katalóg je v kóde a mení sa cez PR (názvy prejdú kontrolou textov); server sa nasadzuje sám, takže výmena kategórií nepotrebuje vydanie appky.
2. **Jedna nová adresa pre appku** vráti aktuálne kategórie pre jazyk: len tie, ktoré sú v okne dátumov a majú dosť schválených otázok. Staré buildy ju nevolajú.
3. **Vypínač** v nastaveniach zo servera, predvolene vypnuté, kým nie je obsah.
4. **Appka (jedno vydanie):** vejár na Úvode a výber kategórií pridajú za sedem stálych aj kategórie zo servera. Keď server neodpovie, ostane sedem stálych. Uložený výber extra kategórie sa pri štarte appky zachová a zahodí sa až po úspešnom načítaní katalógu, v ktorom už nie je; potom sa ticho vráti na „všetky“. Extra karta má farbu z pevnej palety podľa poradia, vzhľad podľa odpovede foundera.
5. **Extra otázky sú oddelené od všetkého ostatného, výslovne.** Hrajú sa, len keď si kategóriu hráč vyberie. Úložisko otázok dostane nový filter „kategória nezačína na `extra-`, alebo je prázdna“ (obyčajné „nerovná sa“ by vyhodilo aj otázky bez kategórie). Použije sa vždy, keď hráč kategóriu nevybral, a tiež v: kandidátoch dennej výzvy, počte dostupných otázok, zdieľaných kvízoch, exporte na web, štatistikách hráča a v prehľade pokrytia pri generovaní. Stráži to test oddelenia podľa vzoru testu vekových pásiem. Dôvod: stála zásoba ostane vyvážená a staré buildy extra otázku nikdy nedostanú.
   - **Prejdená kategória sa neopakuje.** Kolo v extra kategórii, kde hráč už všetko počul, server odmietne s vlastným kódom (ako pri prejdenom balíku), appka ukáže „túto kategóriu máš prejdenú“ a ponuku začať odznova pre extra kategórie neukazuje.
   - **Zásoba sa počíta podľa kanála buildu**, rovnako ako pri rodinných témach: beta vidí aj otázky čakajúce na schválenie, App Store len schválené. Katalóg aj kontrola pred štartom počítajú tým istým spôsobom.
6. **Generovanie:** kategória sa pri importe nastaví výslovne (ako pri rodinných témach), klasifikátor ju neprepíše. Generuje sa z predplatného Claude, sk a cs natívne, en vlastná sada.
7. **Meranie v tom istom PR:** ktorá extra kategória sa začala hrať a koľko kôl; porovnanie s kolami zo stálych kategórií.

Zavrhnuté: zoznam v prepínačoch v databáze (názvy by obišli kontrolu textov a nemali by históriu); nová tabuľka (zbytočná pre pár riadkov); posielať aj sedem stálych zo servera (väčší zásah do appky bez úžitku teraz).

## Kroky (malé PR, za vypínačom)

- [x] 242.1 Odpovede foundera (2026-11-22): tri extra kategórie naraz, raz za mesiac sa vymenia; ukážu sa v tom istom rade za stálymi kategóriami, s označením „nové“ a dátumom, dokedy platia; prvé kategórie: Čarodejnícka škola, Superhrdinovia, Techno a klubová scéna, Rozprávky a animáky (na začiatku bežia tri, štvrtá pribudne pri prvej výmene); detské témy ostávajú v rodinnej sekcii.
- [x] 242.2 Nezávislá kontrola tohto plánu (`/design-soundness`, 2026-11-22): dva nálezy (extra otázky by pretiekli do miešaného kvízu; prejdená kategória by sa opakovala) a tri pripomienky zapracované v bodoch 4 a 5.
- [x] 242.3 Server hotové (PR #948 — oddelenie filtra, PR tento — katalóg): adresa `GET /api/v1/categories/extra?language=` vráti `{key, name, until}`; vypínač `extra_categories_enabled` (predvolene vypnutý, v `/app-config`); okno dátumov v UTC, kategória bez okna sa nikdy neukáže; zobrazí sa až od 60 hrateľných otázok v jazyku (v bete sa rátajú aj nekontrolované). Kódy: 409 `extra_category_exhausted` (prejdená kategória, bez ponuky na reset histórie; aj v predkontrole dostupnosti), 400 `extra_category_invalid` (kľúč mimo okna alebo vypínač vypnutý).
- [x] 242.4 Obsah prvej vlny (2026-11-22): 804 schválených otázok v produkcii, v každej kategórii 61 až 79 na jazyk, štítok `extra-2026-11`. Každá otázka overená proti zdroju druhým nezávislým čítaním (16 vyradených, asi 50 opravených, hlavne slovenské a české mená); podklady v `docs/testing/runs/extra-categories-2026-11-22/` (`verify/`, `final-*.json`). Founder schválil témy 2026-11-22:
  - **Harry Potter** (founder: „to by som sa nebal a napisal rovno“; kategória nesie skutočný názov, opisná záloha „Čarodejnícka škola“ len ak by namietal Apple): postavy a fakulty, kúzla a elixíry, čarovné tvory, miesta a predmety, metlobal, filmy a herci, ako vznikali knihy, preklady a mená po slovensky a česky.
  - **Superhrdinovia** (konkrétne mená a názvy): pôvod hrdinov a schopnosti, zloduchovia, filmy a herci, tímy, história komiksu, kostýmy a vozidlá, rekordy z kín, animované seriály.
  - **Techno a klubová scéna** (founder: „skor take zaujimavosti nez nejake fakty“): kde to vzniklo, legendárne kluby, festivaly, stroje a zvuky, žánre, DJ-i a skladby, rave 90. rokov, scéna na Slovensku a v Česku.
  - **Rozprávky a animáky** (konkrétne mená a názvy): veľké animované filmy, japonská animácia, večerníčky a československé rozprávky, klasické rozprávky a ich pôvod, pesničky, hlasy a dabing, ako sa robí animácia, vianočné rozprávky.
  - Extra otázky sa smú používať aj v príspevkoch na sociálne siete (founder 2026-11-22).
- [x] 242.5 Appka (PR feat/242-ios-extra-categories): vejár a výber čítajú katalóg za stálymi kategóriami so značkou „nové“ a „do dátumu“; pomalá a zlyhaná odpoveď servera = len stále kategórie (testy); uložený `extra-*` výber prežije spustenie, zahodí sa len po úspešnom načítaní bez neho alebo po `extra_category_invalid`; `extra_category_exhausted` = pokojná správa bez ponuky na reset; udalosť `extra_category_quiz_started` (aj v zozname udalostí servera).
- [ ] 242.6 Zapnúť vypínač po teste foundera v bete (TestFlight build na požiadanie). Prvé okno: Harry Potter, Superhrdinovia, Rozprávky a animáky do 22. 12. 2026; Techno a klubová scéna od 23. 12. Pred 23. 12. rozhodnúť, ktoré dve z prvých troch pokračujú, a pripraviť ďalšiu kategóriu.
- [~] 242.8 Druhá vlna (rozhodnutia foundera 2026-12-02, podľa dát v [extra-category-trends-2026-12-02.md](../research/extra-category-trends-2026-12-02.md)): founder chce témy vyberať podľa dát (kiná, streaming, Google Trends, sociálne siete), nie tipovať. Harry Potter a Superhrdinovia pokračujú (Superhrdinovia s doplnením k filmu Avengers: Doomsday), Rozprávky a animáky sa 22. 12. stiahnu. Nové: Videohry (founder čaká hlavne GTA VI), Hunger Games, Duna (founder: „dáva mega zmysel“, ľudia sa niečo dozvedia pred filmom; zaradenie potvrdil 2026-12-02) a krátky vianočný špeciál České a slovenské rozprávky len pre sk a cs („v pohode aj pred sviatkami a počas“). **Žiadne spoilery** („na to si dávaj mega pozor“): pri filmoch v kinách len fakty známe pred premiérou, žiadne úmrtia, konce ani zvraty. Podklady generovania ostávajú len lokálne na agentovom Macu, rovnako ako pri prvej vlne. Techno a klubová scéna pribudne 23. 12. podľa pôvodného plánu (founder 2026-12-02: „nevadí, ak bude viac kategórií, to má veľkú šancu prilákať ľudí“), takže pravidlo troch kategórií naraz už neplatí. Príspevky na sociálne siete môžu byť aj čisto z jednej extra kategórie (techno alebo niektorá nová).
- [x] 242.9 Obsah a katalóg druhej vlny (2026-12-03): 1 575 schválených otázok (Videohry sk 123, cs 123, en 114; Hunger Games 125, 123, 123; Duna 125, 131, 130; Filmové rozprávky sk 80, cs 100; doplnenie Superhrdinovia 48, 47, 51 a Techno 43, 43, 46), štítok `extra-2026-12`. Každá otázka overená proti zdroju druhým čítaním, kontrola spoilerov vyradila 17 otázok. Nové kategórie sa ukazujú od 3. 12. (founder chce využiť filmy, kým sú v kinách), všetky do 31. 1. 2027, Filmové rozprávky do 6. 1. 2027, Rozprávky a animáky končia 22. 12., Techno od 23. 12.
- [x] 242.10 Vianočné zvyky (founder 2026-12-04: „Vianočné a adventné zvyky a tradície“): sk, cs, en, od 4. 12. do 6. 1. 2027 (Traja králi); advent, svätí v advente, štedrá večera, povery, koledy, stromček, kto nosí darčeky, pečivo, betlehemy, Vianoce vo svete, história, trhy a Traja králi. Filmy a rozprávky nie (má ich Filmové rozprávky). **Naživo od 2026-12-07** (founder 12-07: názov „Vianočné zvyky · Vánoční zvyky · Christmas Traditions“, do Troch kráľov, okolo 70 otázok na jazyk kvôli stropu kontroly faktov 10 USD mesačne): 70 schválených v každom jazyku cez QA brány (#238 — kvalita otázok), 48 ďalších len v bete; pred platenou kontrolou bezplatné predčistenie z predplatného (lepší zdroj, len vysvetlenie, jazyková brána) zdvihlo úspešnosť z 50 % na ~85 %; kontrola faktov za celý december doteraz ~4,9 USD (podklady lokálne v `docs/testing/runs/extra-christmas-2026-12-04/`).
- [x] 242.11 Doplnenie 2026-12-08 (founder 12-08: Ultra predplatné, „viac otázok, nepreháňať, zváž ktoré kategórie potrebujú“): stálym kategóriám v sk/cs/en otázky nechýbali (všetky ≥ 68), pod hranicou 60 boli len Harry Potter (sk 53, cs 56, en 53: neukazoval sa nikde) a Animáky (cs 52, en 56). Doplnené na 70 v každej z piatich buniek (80 z 94 prešlo kontrolou faktov), všetky sa zobrazujú; kontrola faktov za december po behu 7,40 USD z 10. Podklady lokálne v `docs/testing/runs/extra-topup-2026-12-08/`.
- [ ] 242.7 Vyhodnotenie po dvoch výmenách: podiel kôl v extra kategóriách, návraty.

## Ako vymeniť kategórie

Katalóg je v kóde (`apps/quiz-agent/app/extra_categories.py`). Výmena = v PR upraviť dátumy `starts` a `until` pri kategóriách (do `until` vrátane, čas UTC), zlúčiť, a server sa nasadí; appka si zoznam načíta sama. Kategória sa ukáže, len keď má v danom jazyku aspoň 60 hrateľných otázok, inak ostane skrytá aj v okne. Bez dátumov sa kategória nikdy neukáže.

## Otvorené

- **Veľmi známe svety v zmiešanej hre** (founder 2026-12-25: úroveň Harryho Pottera áno, úzke fandomy nie). Dnes ich zo zmiešanej hry drží preč len oddelenie z bodu 5 (predpona `extra-`); v stálych kategóriách im nič nebráni, ale je ich tam pár (Harry Potter po 2 otázky v sk, cs a uk z decembrových dávok). Pustiť celú kategóriu Harry Potter dnu nestačí:
  - Kategória je písaná pre fanúšikov: v ukrajinskej dávke je ľahkých len 28 z 96.
  - Výber dáva každej kategórii rovnaký diel, takže by každý pustený svet tvoril asi osminu zmiešanej hry a míňal by zásobu vlastnej kategórie.
  - Ktoré svety okrem Harryho Pottera sú dosť známe, je produktové rozhodnutie.
  - Návrh: founder schváli krátky zoznam svetov; asi 10 až 15 ľahkých otázok na svet a jazyk sa napíše priamo do stálych kategórií (`entertainment`, `movies-music`) bežným postupom. Kód ani databáza sa nemenia.

## Riziká

- Bez obsahu je funkcia prázdna: päť kategórií × 60 otázok × tri jazyky je asi 900 schválených otázok, najväčšia časť práce.
- Kategória, ktorú hráč rozohral, zmizne pri výmene. Zmierenie: na karte vidieť, dokedy je dostupná.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#242 — Extra kategórie zadarmo na striedačku** (founder 2026-11-22) — platené kategórie zatiaľ nie; tri bezplatné tematické kategórie naraz, mesačná výmena, v rade za stálymi; server, appka aj 804 overených otázok (Harry Potter, Superhrdinovia, Techno a klubová scéna, Rozprávky a animáky; sk/cs/en) hotové a v produkcii za vypnutým vypínačom; ostáva test foundera v bete (TestFlight build na požiadanie), potom zapnúť vypínač; výmena 23. 12. — [plán](../issues/issue-242-extra-categories-rotation.md) · [rešerš](../research/paid-extra-categories-2026-11-22.md) **12-04:** vlna 2 naživo: 1 575 schválených otázok (Videohry, Hunger Games, Duna, Filmové rozprávky sk/cs, doplnenie Superhrdinov a Techna), Techno sa ukáže 23. 12. **12-07:** Vianočné zvyky naživo (sk/cs/en po 70 otázok, do 6. 1.) **12-08:** Harry Potter (sk/cs/en) a Animáky (cs/en) doplnené na 70, znova viditeľné
