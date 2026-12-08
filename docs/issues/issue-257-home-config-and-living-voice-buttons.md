# #257 — Úvod ako nastavenie hry a živé hlasové tlačidlá

**Triage:** enhancement · ready-for-human (vzhľad rozhodnutý 2026-12-08, founder ešte nepovedal, kedy sa má stavať)
**Zdroj:** founder 2026-12-08, štyri stránky `/decide` v session quiz-agent-70 (odpovede z toho istého dňa).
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
| Skryté nastavenia | Nevýrazné „Všetky nastavenia hry“ rozbalí: počet otázok, čas na otázku, jazyk, kedy ukázať odpovede, S deťmi. Otázky s obrázkami sa nezobrazujú (ešte ich nemáme). |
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

Rozhodnutie z mojej strany (bežná vec vzhľadu): vedľajšie tlačidlo na bielej karte má svetlosivé telo, inak by na bielom zaniklo.

## Ako to dnes funguje (stav 2026-12-08)

- Hlas a hra na čas sa prepínajú v okne „Ako hráš“; na Úvode sú len ako sivý súhrn. Sú to dva nezávislé prepínače.
- Povely rozpoznáva telefón sám a priebežne: appka už má stav „počuje / rozpoznáva slovo / rozpoznané / nerozumel“ a živú hlasitosť pri nahrávaní odpovede. **Neoverené:** či je živá hlasitosť dostupná aj počas počúvania povelov.
- Na Úvode appka nepočúva. Slovo „štart“ bolo ako povel vyradené 2026-11-22 (dôvody: #122 — spätná väzba na hlasové povely a slovo „štart“).
- Slovenčina beží na diktovacom rozpoznávaní, nie na rýchlejšom (to slovenčinu nevie).
- Hlasitosť hlasu dnes v appke nie je vôbec.

## Kroky (jeden krok = jeden PR)

1. **257.1 Živé tlačidlo** ako spoločný prvok: orb pod slovom, svetlo po slove, plnenie, hlavné a vedľajšie, odtiene, stav „rozpoznané“. Pri obmedzenom pohybe stojí. Hotové, keď ho founder vidí v simulátore vo svetlom aj tmavom vzhľade vedľa živej ukážky.
2. **257.2 Hra:** nový spodný rad, „Zopakuj“ pri otázke, pás preč, pásik „Vyhodnocujem“, ťuk na „Počúvam“ ukončí nahrávanie, zvýraznenie možnosti, hovorené pokyny a tón. Stavy, ktoré pás hovoril navyše (povely vypnuté, mikrofón zakázaný, „nerozumel som“), musia mať nové miesto.
3. **257.3 Úvod:** dlaždice, riadky, hlasitosť, skrytá skupina, haptika a animácie, zánik okna „Ako hráš“.
4. **257.4 Povolenia** pri zapnutí „Hlasom“: naše okno, potom systém; čo keď hráč odmietne.
5. **257.5 Hlasový Štart** na Úvode: počúva len pri zapnutom hlase a len kým je Úvod na obrazovke.
6. **257.6 Zrušenie úvodného nastavenia** z #253, nový hráč ide rovno na Úvod.
7. **257.7 Vizuálne pravidlá:** výnimka pre hlasové tlačidlá z pravidiel o prechodoch farieb a pulzovaní, zápis do `docs/design/visual-style.md` a katalógu.

Poradie: 1, potom 2 a 3 (dajú sa robiť vedľa seba), potom 4, 5, 6. Krok 7 spolu s krokom 1. Každý krok má vlastnú analytickú udalosť tam, kde pribúda správanie (zapnutie hlasu, odmietnuté povolenie, hlasový Štart).

Animácie sa dajú spraviť nástrojmi od Apple, bez cudzej knižnice (rešerš 2026-12-08 je v odpovedi session, odkazy na prvej stránke `/decide`).

## Čo treba ešte rozhodnúť s founderom (neblokuje krok 1)

- Čo viditeľne spraví dlaždica „Na čas“ okrem vlastnej animácie (founder 12-08: „pri rýchlom neviem teraz povedať“).
- Hlasitosť: je to nová vec. Má meniť len hlas appky, alebo hlasitosť telefónu?
- Hráči, ktorí už majú hlas zapnutý: nechať im ho, alebo aj im vypnúť podľa nového predvoleného stavu? (Návrh: nechať.)
- Úvod pri hre s deťmi a pri veľkom písme: dnes majú vlastné rozloženie.
- Tmavý vzhľad: hlavné tlačidlo je v ňom svetlé, orb treba ukázať aj tam.

## Riziká pre hráčov

- Hlasový Štart znamená mikrofón zapnutý už na Úvode (značka mikrofónu, batéria, omylom spustená hra).
- Bez pásu nesmie ostať hráč bez vysvetlenia, keď povely nejdú (vypnuté, zakázaný mikrofón, vyčerpaný limit hlasu).
- V hluku sa môže stať, že appka ticho nespozná; poistkou je ťuknutie na „Počúvam“ a časový limit.
- Zoznam miest, ktoré sa pri prestavbe nesmú rozbiť: [`docs/design/redesign-194-critical-spots.md`](../design/redesign-194-critical-spots.md).
