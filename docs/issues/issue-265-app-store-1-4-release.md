# #265 — Verzia 1.4 do App Store: od textov po podanie na kontrolu

**Triage:** enhancement · in-progress
**Status:** 2026-12-25: 1.4 aj 1.5 sú vonku, príspevky schválené a zverejnené. Do 28. 12. sledovať pády, recenzie a nákupy; opraviť znenie 91 zadržaných detských otázok; prefotiť obrázky vlastných stránok v obchode. · Staršie: 2026-12-20: **1.4 (build 100) je v App Store od 2026-12-19.** Web trubbo.app je na 1.4, verzia v kóde je 1.5. Sekcia „S deťmi“ je od 12-20 zapnutá aj hráčom z App Store (`family_mode_enabled_app_store`): sk, cs aj en majú aspoň 30 schválených otázok na každú zo šiestich tém (behy `docs/testing/runs/kids-*-2026-12-20/`). Prepínače sa menia cez workflow `app-switches`.

**Ostáva:**
- Čaká na foundera: schválenie prerobených príspevkov na siete.
- Udalosť „Hra spolu na sviatky“ sa nerobí (founder 2026-12-21: „ani jedno neni dobre, radsej nedavat asi“); PR #1286 (udalosť do obchodu, návrh) zatvorený, Applu nič neodišlo.
- **1.5 (build 101) je podaná na kontrolu Applu 2026-12-21** (founder: „Hneď do App Store, bez mojej skúšky“), vydá sa sama po schválení. Obsah: nová inštalácia začína s hlasom a hrou na čas. „Čo je nové“ a poznámky pre kontrolórov sú na 1.5 (hlas zapnutý po inštalácii, „S deťmi“ ako rodinné nastavenie).
- **2026-12-30: limit len na hlas platí aj pre App Store** (founder: „Zapni ho hneď“). `voice_only_max_build` zrušený, ostatné prepínače bez zmeny; platí od buildu 97. Popis v App Store je pripravený v `fastlane/metadata`, Apple ho prijme až s ďalšou verziou. Riadok nižšie je predošlý stav.
- **Limit len na hlas je od 2026-12-21 zapnutý iba pre betu** (buildy 97 až 99, 100 hlasových odpovedí zadarmo; prepínače `voice_only_limit`, `voice_only_min_build` 97, `voice_only_max_build` 99, `voice_only_free_voice_answers` 100). Buildy z App Store (100, 101) ostávajú na starých pravidlách. `room_partial_pack_min_build` ostal vypnutý (týkal by sa aj App Store). Nový beta build bude mať číslo nad 99: vtedy posunúť okno.
- Príspevky na siete prerobené 12-21 (o čom Trubbo je, nie čo sa zmenilo), čakajú na schválenie foundera (PR #1281 — príspevky a video k vydaniu 1.4).
- Sedem dní po vydaní sledovať pády, recenzie a nákupy; minimálnu verziu nezvyšovať.
- Ukážkové video do obchodu ide s ďalšou verziou. Vlastné stránky produktu: obrázky rebríčka a denného kvízu prefotiť z nového vzhľadu.
- Detské otázky: zadržané (sk 39, cs 36, en 16) čakajú na opravu znenia; slabšie schválené sú vypísané v behoch.
- Zistené popri tom: export údajov hráča neobsahuje históriu otázok; `fastlane/metadata/README.md` je zastaraný; dátum účinnosti podmienok na webe; výzva na hodnotenie možno v 1.5 (founder: „zatial nie, mozno ta 1.5, uvidime“).

## Stav zistený 2026-12-18

- V App Store je verzia 1.3 (build 95), schválená a v predaji. V bete je 1.4, najnovší build 99 (2026-12-16).
- Build z bety sa do App Store podať nedá: beta je samostatná appka „Trubbo Beta“. Pre App Store sa z toho istého kódu stavia vlastný build (značka `ios/1.4-bNN-store`). Od buildu 99 pribudlo na `main` 9 zmien, žiadna v appke, takže nový build = to, čo testeri majú.
- Od 1.3 je v appke 232 zmien. Hlavné pre hráča: nový Úvod ako nastavenie hry, hlasové tlačidlá a „Štart“ hlasom, opravy rozpoznávania odpovedí, vysvetlenie pri každom výsledku, nahlásenie otázky, „Overené · zdroj“, limit hlasových odpovedí a balík 100 otázok za 1,99, sekcia pre deti, vianočná a trendové extra kategórie.
- Prepínače na serveri pre hráčov z App Store: hra spolu zapnutá, denná výzva zapnutá, sekcia pre deti **vypnutá**. Ukrajinčina je v buildu pre App Store skrytá (zámer, 2026-11-27).
- Otázky pre App Store (len schválené, dlhé nad 30 slov sú zadržané): en 1 706, sk 1 451, cs 1 459.
- Texty do App Store pre 1.4 sú napísané (2026-12-10, sk, cs, en-GB, en-US). Obrázkov je stále 10 a obrázok Úvodu vznikol pred finálnym Úvodom bez spodnej lišty; rozhodnutie z 2026-12-10 (4 až 5 výpovedných obrázkov) ešte nie je premietnuté.
- Vlastné stránky v obchode a udalosť dennej výzvy sú schválené Applom (2026-12-02), používajú staré obrázky.
- Web trubbo.app: posledná zmena 2026-12-07, ukazuje appku spred nového Úvodu.
- Posledné dva behy vydania do bety skončili chybou: prvý na teste klikania, druhý až po nahratí buildu, na zapísaní značky (GitHub odmietol značku, lebo commit mení súbor workflowu). To isté by zlyhalo pri buildu pre App Store.
- Kalendár: Apple kontroluje okolo Vianoc pomalšie; náš vlastný postup radí podávať do polovice decembra. Podanie 19. až 20. 12. znamená schválenie možno až po sviatkoch.
- Neoverené: stav App Privacy voči novým funkciám (nahlásenie otázky, história otázok na serveri), žiadosť o vyzdvihnutie v App Store (220.10) a či beh `store=true` spúšťa plnú kontrolu.

## Rozhodnutia

Founder 2026-12-18 (rozhodovacia stránka, session 7b):

| Otázka | Rozhodnutie |
|---|---|
| Kedy podať | Hneď po príprave, cieľ 19.–20. 12. |
| Sekcia pre deti v App Store | Zapnúť spolu s 1.4 |
| Ukážkové video v obchode | Áno, už pre 1.4 |
| Výzva na hodnotenie v appke | „zatial nie, mozno ta 1.5, uvidime“ |
| Čím vydanie oznámiť | Príspevky a krátke video na sociálnych sieťach · web · nová udalosť v App Store (bez e-mailu testerom, bez článku) |

Pokyn k podaniu (poznámka pri videu): „idealne aby si zadal build na review samostatne bez mojich rozhodnuti a co treba rozhodnut mnou, tak to spravim zajtra napriklad“. Čítam to tak (interpretácia agenta): podanie na kontrolu nečaká na foundera; ak video alebo sekcia pre deti potrebujú jeho rozhodnutie, nesmú podanie zdržať a idú za ním.

Už rozhodnuté skôr, nepýtať sa znova: vydanie hneď všetkým, bez postupného (2026-12-03) · App Store len otázky po kontrole faktov (2026-12-04) · 4 až 5 obrázkov, prvý overené otázky s vysvetlením, potom hlas, rýchla hra, hra spolu, piaty vlastný balík; „Čo je nové“ tri až štyri riadky, pointa = jednoduchšie ovládanie (2026-12-10) · žiadne ceny na sociálnych sieťach, texty neutrálne a nie „na cestu“ · ukrajinčina v App Store skrytá.

## Kroky

Každý krok = jeden malý PR alebo jedna operácia. Kroky 1 až 5 idú súbežne, 6 až 8 po nich.

### 1. Appka pripravená na build pre App Store
- 265.1 Opraviť zapisovanie značky po nahratí buildu (príčina vyššie), aby beh pre App Store neskončil chybou. Overiť, že beh pre App Store spúšťa plnú kontrolu.
- 265.2 Zostaviť variant pre App Store lokálne v režime Release a prejsť ho v simulátore: žiadne nástroje pre testerov, ukrajinčina skrytá, nový Úvod, hra spolu, denná výzva, nahlásenie otázky, nákupy a limit hlasových odpovedí, sekcia pre deti podľa rozhodnutia. Výsledok do `docs/testing/runs/`.
- 265.3 Prejsť otvorené pripomienky z bety (#263 — pripomienky z bety 2026-12-14, #260 — pripomienky testerov 2026-12-13, #257 — Úvod ako nastavenie hry) a Sentry za buildy 97 až 99: nič z toho nesmie byť pád ani slepá ulička. Čo nie je blokujúce, ostáva na 1.5.
- Hotovo, keď: lokálny build pre App Store prejde celým zoznamom bez nálezu, alebo sú nálezy opravené.

### 2. Obsah a server
- 265.4 Skontrolovať, čo uvidí hráč z App Store: počty schválených otázok po kategóriách a jazykoch (žiadna kategória ani obťažnosť prázdna alebo pod jednu hru), vianočná a trendové extra kategórie viditeľné, denná výzva na najbližších 14 dní.
- 265.5 Prepínače pre App Store nastaviť podľa rozhodnutí; minimálnu verziu nedvíhať, kým je 1.4 v kontrole. Overiť, že verzia 1.3 funguje ďalej (hráči, čo neaktualizujú).
- Hotovo, keď: kontrola vypíše počty a žiadna kombinácia v appke nevedie na prázdny kvíz.

### 3. Texty do App Store (sk, cs, en-GB, en-US)
- 265.6 „Čo je nové“: tri až štyri riadky, pointa jednoduchšie ovládanie; doplniť vysvetlenie pri každej odpovedi a overený zdroj, ak sa zmestí bez nafúknutia.
- 265.7 Popis, podnadpis, propagačný text a kľúčové slová prejsť voči 1.4: nový Úvod, limit hlasových odpovedí a ceny (text nesmie sľubovať viac, než bezplatná verzia dáva), hra spolu, denná výzva, overené otázky. Kľúčové slová podľa #220 — marketing v App Store.
- 265.8 Poznámky pre kontrolórov Applu: nový postup spustenia hry (Úvod, Štart), kde nájsť nahlásenie otázky, ako funguje limit hlasových odpovedí a nákupy, bez prihlásenia.
- 265.9 Texty nákupov a ich obrázky pre kontrolu: sedia s cenou 1,99 za 100 otázok a s tým, na čo sa kredity míňajú. Nový alebo zmenený nákup treba pridať ku kontrole (prvý raz len ručne v App Store Connect).
- Pravidlá: `docs/design/copy-style.md`, bez pomlčiek, tykanie, všetky štyri jazyky naraz. Píše model úrovne Opus alebo vyšší. Hotovo, keď prejde kontrola limitov Applu a nezávislé čítanie textov.

### 4. Obrázky do App Store
- 265.10 Nové zábery z finálnej 1.4 (reálne otázky, žiadne vymyslené dáta) a sada 5 obrázkov v rozhodnutom poradí, sk, cs, en. Tlačidlo „Spolu“ / „Together“ na Úvode.
- 265.11 Vlastné stránky v obchode a kartu udalosti prestavať na nové obrázky; poslať na kontrolu spolu s verziou.
- Hotovo, keď: founder obrázky videl na stránke (pravidlo: všetko na posúdenie ukázať) a sú nahrané nanečisto bez chýb.

### 5. Právne a údaje v App Store Connect
- 265.12 App Privacy porovnať s tým, čo 1.4 zbiera navyše (nahlásenia otázok, história otázok na serveri, hlasové odpovede); podľa toho upraviť štítky a zásady ochrany súkromia na webe (sk, cs, en).
- 265.13 Sekcia pre deti sa zapína s 1.4: pred podaním posúdiť pravidlá Applu pre obsah pre deti (hlas detí, služby tretích strán, vekové hodnotenie 12+, texty v obchode) a overiť, čo zapnutie spraví hráčom na 1.3. Zapnúť pred podaním, aby ju kontrolóri videli.
- 265.14 Čítacia kontrola pripravenosti v App Store Connect: zmluvy, dostupnosť v krajinách, kontakt pre kontrolórov, šifrovanie.

### 6. Web trubbo.app
- 265.15 Úvodná stránka a stránky sk, cs, en: obrázky a texty podľa 1.4 (nový Úvod, hlas, overené otázky, hra spolu), rovnaké obrázky ako v obchode. Časté otázky doplniť o limit hlasových odpovedí a nahlásenie otázky. Skontrolovať odkazy na obchod a na betu.
- Nasadiť až v deň vydania (web nesmie sľubovať, čo v obchode ešte nie je); pripraviť v PR vopred.

### 7. Build, nahratie a podanie
1. Build pre App Store z `main` (plná kontrola na našom Macu, asi hodina), značka `ios/1.4-bNN-store`.
2. Nahrať texty, poznámky, obrázky, vlastné stránky najprv nanečisto, potom naostro.
3. Nainštalovať nahratý build cez TestFlight živej appky a prejsť krátky zoznam z kroku 265.2 na telefóne (founder alebo agent na mba).
4. Podanie na kontrolu: founder ho 2026-12-18 povolil bez ďalšieho čakania na neho (pozri Rozhodnutia). Vydanie po schválení: automaticky, hneď všetkým.
5. Zamietnutie: oprava na `main`, nový build, odpoveď Applu, podať znova.

### 8. Oznámenie a dni po vydaní
- 265.16 Pripraviť vopred, zverejniť až keď je 1.4 v obchode: príspevky a krátke video „čo je nové“ (sk, cs, en; týždenná dávka W52/W01) a nová udalosť v App Store. Príspevky a video pripravené (karusel 5 strán + tiché video 14 s, sk/cs/en; po pripomienkach 12-21 ukazujú, čo je Trubbo, nie čo sa zmenilo): `apps/social-studio/demo/release-1.4.json`, čakajú v `batches/release-1.4.json` (stav `hold`, publikovanie ich nevidí); postup v deň vydania je v PR.
- 265.19 Ukážkové video do obchodu pre 1.4 (len zábery z appky, 15 až 30 s, sk, cs, en); nesmie zdržať podanie.
- 265.17 Žiadosť o vyzdvihnutie v App Store (220.10): Apple chce 2 až 3 týždne vopred, pre 1.4 neskoro; podať ju teraz pre 1.5.
- 265.18 Hneď po vydaní: zdvihnúť verziu na 1.5 (inak ďalšie nahratie zlyhá), nasadiť web, spustiť príspevky. Prvých 7 dní denne: pády v Sentry, recenzie, nákupy, podiel hráčov na 1.4. Mail founderovi len pri dopade na hráčov.

## Riziká

- **Vianoce:** schválenie sa môže posunúť za sviatky; vianočná kategória potom príde neskoro. Server ju vie ukázať aj hráčom na 1.3, ak to appka 1.3 podporuje (overiť v 265.4).
- **Zmena nákupov a limitu hlasu** je najčastejší dôvod otázok od Applu; preto presné poznámky pre kontrolórov a obrázky nákupov.
- **Nový Úvod bez dlhšieho testu v aute:** #263 čaká na test foundera. Ak test nájde vážnu chybu počas kontroly, build sa v podaní vymení (stiahnuť z kontroly, podať nový).
- **Sekcia pre deti:** founder ju zapína s 1.4. Prepínač nevie rozlíšiť verziu, takže po zapnutí ju uvidia aj hráči na 1.3 (funguje im). Pred zapnutím: zásady súkromia doplnené o hlas dieťaťa, texty v obchode bez tvrdenia „kvíz pre deti“, popis pre kontrolórov vysvetľuje, že hrá rodič. USA: právnik je voliteľný, riziko founder prijal 2026-11-18; poistka je skrytie sekcie podľa krajiny.

## Mimo rozsahu

Ukrajinčina v App Store · darček za vernosť · skracovanie zvyšných dlhých otázok (beží v #261 — priame otázky) · iPad obrázky (appka je len pre iPhone, overiť v 265.14).

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#265 — Verzia 1.4 do App Store: od textov po podanie na kontrolu** (founder 2026-12-18) — **1.4 je v App Store od 12-19**, web je na 1.4, sekcia pre deti zapnutá aj v obchode 12-20; udalosť v obchode zrušená 12-21; 1.5 podaná Applu 12-21, limit len na hlas zapnutý iba v bete 12-21; ostáva: schválenie príspevkov na siete, sledovanie po vydaní. Plán: [issue-265](../issues/issue-265-app-store-1-4-release.md)
