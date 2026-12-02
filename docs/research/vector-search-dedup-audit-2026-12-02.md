# #229 — Kontrola vyhľadávania otázok a duplicít: zistenia (2026-12-02)

Session: nočná kontrola #229 (agent, 2026-12-02). Plán: [issue-229](../issues/issue-229-vector-search-dedup-audit.md).

**Dáta:** produkcia na Hetzneri (`trubbo-prod`), čítané len cez spojenie s vynúteným režimom „iba čítanie“ (`default_transaction_read_only=on`). Nič sa nezapísalo, nič sa nenasadilo. Stav databázy k 2026-12-02 večer: 5 054 riadkov s embeddingom, z toho **3 079 schválených otázok** v korpuse (en 1 174, sk 807, cs 798, uk 300).

**Náklady:** dvojice som posudzoval sám (predplatné). Platené bolo len opätovné vytvorenie embeddingov na kontrolu zastaraných (~6 700 krátkych textov cez prod kľúč OpenRouter, odhad pod 0,01 USD).

## Krátko

1. **Kontrola duplicít chytá takmer doslovné kópie, ale nechytá tú istú vec povedanú inak.** V schválenom korpuse je odhadom **~25 dvojíc v tom istom jazyku**, ktoré sa pýtajú na ten istý fakt alebo jedna prezrádza odpoveď druhej, a **~15–18 % natívnych sk/cs otázok má anglické „dvojča“** s tým istým faktom. Slovenský alebo český hráč môže dostať obe.
2. **Zbytočne zahodených rôznych otázok je málo,** ale presne sa to overiť nedá: logy nezapisujú, s ktorou otázkou sa kandidát zrazil.
3. **Pokrytie je výborné:** všetky živé otázky korpusu majú embedding, zastaraný po prepise textu je **1 z 3 367**. Chroma už nie je (vyradená v #41 — vyradenie ChromaDB), takže nemá čo byť nesynchronizované.
4. **Mimo duplicít sa vektorová databáza využíva slabo a v hre trochu zle:** výber otázok v hre radí podľa podobnosti s pevnou vetou („moderately challenging question“), takže každý nový hráč začína z tých istých 50 otázok a niektoré kategórie sú nadreprezentované.
5. **Pre #228 (vlastný balík vždy plný):** podobnosť zadania hráča s otázkou sama „fakt vysokú zhodu“ nezaručí. Návrh nižšie.

## 1. Ako to dnes funguje (229.1)

**Kde sa embeddingy vytvárajú:** pri uložení novej otázky (generovanie, import). Model `text-embedding-3-small` (1 536 čísel), cez OpenRouter. Ukladajú sa dva:
- `embedding` = len text otázky, v jazyku otázky (sk otázka po slovensky).
- `embedding_qa` = otázka + odpoveď (z #170 — kontrola duplicít a riadenie pokrytia tém). Pokrytie 99,4 % živých riadkov (chýba 19 čakajúcich en).
- Riadky vlastných balíkov embedding často nemajú (30 z 56 sk, 30 z 30 cs) — zámerne, hra ich nehľadá podľa podobnosti.

**Kde sa čítajú:**

| Miesto | Čo robí | Prah | Stav v produkcii |
|---|---|---|---|
| Generovanie korpusu: kontrola voči korpusu | zahodí kandidáta, ak je otázka podobná uloženej | 0,85 (od #36 — quiz-pack-api fáza 2, ručne) | zapnuté |
| Generovanie: otázka+odpoveď voči korpusu | to isté nad `embedding_qa` | 0,90 (#170 — kontrola duplicít) | **vypnuté** (`DEDUP_QA_EMBEDDING`) |
| Generovanie: sudca „ten istý fakt?“ | pre najbližšiu zhodu 0,70–0,85 sa spýta modelu | 0,70 (#170 — kontrola duplicít, z dávky 2026-08-07) | **predvolene vypnutý**, v návodoch na generovanie sa nezapína |
| Vlastné balíky: v rámci balíka | podobnosť medzi otázkami balíka + sudca na 2 najbližšie | 0,85 | zapnuté (`PACK_SUBTHEMES=1`, sudca predvolene zapnutý) |
| Hra: výber ďalšej otázky | zoradí kandidátov podľa podobnosti s vetou z nastavení, vezme 50, potom vyberie najodlišnejšiu od posledných 3 | — | zapnuté |
| Denná výzva, balíky, zdieľaný kvíz | náhodný výber, embeddingy sa nepoužívajú | — | — |

**Jazyky:** kontrola voči korpusu porovnáva naprieč všetkými jazykmi aj stavmi (aj archivované, zamietnuté a riadky zákazníckych balíkov). Lenže embedding rovnakého faktu v slovenčine a angličtine má podobnosť len ~0,4–0,75, takže naprieč en↔sk/cs prakticky nič nechytí. Naopak sk↔cs (blízke jazyky) má 0,80–0,94.

**Index a rýchlosť:** po zrušení ivfflat (PR #540 — zrušenie ivfflat indexu) žiadny vektorový index, každé hľadanie prejde celú tabuľku. Meranie na produkcii: celá tabuľka (5 054 riadkov) **55 ms**, výber otázky v hre **14 ms**. Čas rastie s počtom riadkov: pri ~50 000 by to bolo okolo pol sekundy. Do ~20 000 riadkov netreba nič robiť.

## 2. Chytá kontrola duplicity naozaj duplicity? (229.2)

Postup: pre všetky schválené otázky som spočítal podobnosť každej s každou (4,7 mil. dvojíc), vybral vzorku dvojíc v pásmach okolo prahov a najbližších susedov naprieč jazykmi, a každú dvojicu posúdil: **duplicita** = kto vie odpoveď na jednu, vie aj druhú (vrátane „prezrádza“: text jednej obsahuje odpoveď druhej).

### V tom istom jazyku

| Pásmo podobnosti | Dvojíc v korpuse | Posúdených | Duplicita |
|---|---|---|---|
| ≥ 0,85 (nad prahom) | 2 | 2 | **2** (Jingle Bells vo vesmíre; Kristína/Horehronie) |
| 0,80–0,85 | 9 | 9 | **5** (napr. Perinbaba ×3, Soľ nad zlato) |
| 0,75–0,80 | 18 | 18 | **5** (Gangnam Style, Alcock a Brown, snooker 147…) |
| 0,70–0,75 | 48 | 30 | **9** (kapor vo vani, Farma vo vinohradoch, mikrovlnka…) |

- **Nad prahom 0,85 je presnosť vysoká** (2 z 2 sú naozaj duplicity, obe sa do korpusu dostali obídením kontroly — vznikli v tej istej dávke alebo cez import).
- **Pod prahom uniká veľa:** odhadom **~25 duplicitných dvojíc** v 0,70–0,85, čo je ~1,6 % schválených otázok. Najčastejšie v aktuálnych témach (Farma, SuperStar, Perinbaba), kde vzniklo viac otázok k jednej udalosti a jedna v úvode prezradí odpoveď druhej.
- Nižšie než 0,70 som v tom istom jazyku nevzorkoval; duplicity tam podľa medzijazykových dát pravdepodobne ešte sú, len zriedkavejšie.

### Naprieč jazykmi

| Vzorka | Posúdených | Duplicita | Podobnosť duplicít |
|---|---|---|---|
| Natívna sk otázka → najbližšia anglická | 35 | **5** | 0,38–0,62 |
| Natívna cs otázka → najbližšia anglická | 25 | **6** | 0,50–0,74 |
| sk/cs a en s rovnakou odpoveďou (71 dvojíc v korpuse) | 40 | **24** | 0,38–0,80 |
| sk↔cs nad 0,70 | 80 | takmer všetky | 0,70–0,94 |

- **11 zo 60 natívnych sk/cs otázok (18 %) má v angličtine otázku na ten istý fakt** (Wonder Woman a detektor lži, Hulk bol sivý, kryptonit z rozhlasu, Gangnam Style…). Slovenský a český hráč dostáva aj anglické otázky (preložené), takže tieto dvojice reálne môže počuť obe. Prah 0,85 ich nikdy nechytí; najvyššia nameraná bola 0,80.
- **sk↔cs dvojčatá sú v poriadku pre hráča** (sk a cs hráči sa nestretnú), ale kontrola ich vidí ako duplicity: česká otázka generovaná po slovenskej na rovnakú tému padne nad 0,85, hoci českému hráčovi by chýbala. V korpuse je 15 takých dvojíc nad 0,85, 44 nad 0,80. To je mechanizmus **zbytočného zahadzovania**.
- Vedľajší nález: aspoň jeden riadok označený ako `cs` má anglický text (Fabric / Smithfield).

### Koľko kontrola zahadzuje a čo robí sudca

Z logov generovania v `docs/testing/runs` (2 978 behov kontroly, október–december): **8 110 ponechaných, 72 zahodených pre podobnosť (0,9 %)**, 19 pre ten istý fakt v dávke, 2 pre podobné slová v dávke. Sudca „ten istý fakt?“ bežal len občas: **15 volaní, 9 zahodení (60 %)**. Ide cez Sonnet; na predplatnom 0 USD, cez API rádovo pol centa za volanie. Teda: tam, kde bežal, mení výsledok často a stojí takmer nič.

Logy nezapisujú, s ktorou uloženou otázkou sa zahodený kandidát zrazil, takže **„koľko rôznych otázok sa zbytočne zahodilo“ sa nedá spočítať priamo**. Nepriamo: v tom istom jazyku je presnosť nad 0,85 vysoká (2 z 2) a v 0,80–0,85 je to pol na pol (5 z 9), takže pri 0,85 pravdepodobne zbytočne padá málo. Zbytočné padanie hrozí hlavne pri sk↔cs (vyššie).

### Pokrytie

- Chýbajúce embeddingy: **0** v živom korpuse; `embedding_qa` chýba 19 čakajúcim en otázkam.
- Zastarané po prepise textu: **1 z 3 367** (cs otázka o kominárovi, podobnosť uloženého a nového 0,87). Pri `embedding_qa` 2 mierne odchýlky.
- Postgres vs Chroma: Chroma je vyradená (#41 — vyradenie ChromaDB), v produkcii nie je, nemá sa s čím rozísť. Lokálny priečinok `chroma_data/` je už len mŕtvy pozostatok.

## 3. Používame vektorovú databázu dobre? (mimo duplicít)

**Výber otázky v hre:** dotaz je pevná veta podľa obťažnosti („moderately challenging question“), z nej sa zoradí celý korpus a vezme 50 najbližších. Výsledok pre nového anglického hráča, stredná obťažnosť (499 otázok):

| Kategória | Podiel v korpuse | Podiel v prvých 50 |
|---|---|---|
| šport | 9 % | **26 %** |
| veda a príroda | 23 % | 38 % |
| zábava | 27 % | **12 %** |

Každý nový hráč začína z tých istých 50 otázok a postupuje korpusom v rovnakom poradí. Výber „najodlišnejšej od posledných 3“ je dobrý nápad, ale naprieč jazykmi nefunguje (preložená en a natívna sk otázka na ten istý fakt sú si „vzdialené“).

**Nevyužité príležitosti:** pokrytie tém (kde je korpus tenký) sa robí cez kategórie a podtémy, nie cez embeddingy; doplnenie vlastného balíka z knižnice (#228) ešte neexistuje; hotové balíky (#225 — opätovné použitie vlastných balíkov) sa skladajú bez podobnosti.

## 4. Prah pre #228 — doplnenie vlastného balíka z knižnice (229.3)

Zmeral som podobnosť 10 zadaní v štýle hráčov (en: Harry Potter, F1, Vianoce vo svete, dinosaury pre deti, Marvel, berlínske techno kluby, LEGO; sk: hrady a povesti, vianočné zvyky, Marvel) s otázkami korpusu.

- Relevantné otázky majú 0,38–0,61, ale **nerelevantné tiež až 0,60** (pri „Vianočné zvyky na Slovensku“ je najvyššie veľkonočný korbáč 0,597; pri „Berlin techno clubs“ Detroit 0,598).
- Pri prahu 0,45 bolo na tému ~73 % otázok (41 z 56). Žiadny prah zadanie→otázka nedáva „istotu“.

**Návrh:** tri kroky, všetky musia platiť:
1. Predvýber: podobnosť zadania a otázky **≥ 0,50** (en) a **≥ 0,55** (sk/cs, slovenčina má celkovo vyššie hodnoty), max 20 kandidátov, rovnaký jazyk, len schválené, nie hrané hráčom.
2. Kandidát je **0,65–0,85** podobný aspoň jednej otázke, ktorá už v balíku je (tá istá téma, ale nie ten istý fakt; nad 0,85 by bol duplicita).
3. Model potvrdí „presne na zadanie“ (ako plán #228 už počíta). Bez tohto kroku by asi každá štvrtá doplnená otázka bola mimo.

Pri úzkych témach (LEGO, dinosaury) korpus nemá skoro nič nad 0,45, takže doplnenie z knižnice tam reálne nepomôže; balík musí doplniť generovanie.

## 5. Navrhované opravy (zoradené)

| # | Čo | Prečo | Náročnosť |
|---|---|---|---|
| 1 | **Medzijazykové dvojčatá:** pri sk/cs kandidátovi porovnať aj voči anglickému korpusu cez rovnakú odpoveď + sudcu (alebo cez anglický preklad otázky), a jednorazovo prejsť existujúce sk/cs ↔ en dvojice (71 s rovnakou odpoveďou, ~60 % duplicity) | 18 % natívnych otázok má en dvojča, hráč počuje fakt dvakrát | stredná |
| 2 | **Zapnúť sudcu „ten istý fakt?“ (`DEDUP_GRAYZONE_JUDGE`) v generovaní korpusu** a jednorazovo prejsť ~75 dvojíc 0,70–0,85 v korpuse (návrh na archiváciu, founder schváli) | odhadom ~25 duplicít uniká; sudca tam, kde bežal, chytil 9 z 15; na predplatnom zadarmo | malá |
| 3 | **Výber v hre bez pevnej vety:** náhodný (alebo rovnomerne podľa kategórií) výber kandidátov, embeddingy len na „odlišná od posledných“ | dnes všetci začínajú z tých istých 50 otázok, šport 3× nadreprezentovaný | malá až stredná (zmena správania hry — ukázať foundrovi) |
| 4 | **Kontrolu voči korpusu obmedziť na rovnaký jazyk (sk a cs zvlášť) a živé riadky;** rozhodnúť, či archivované majú blokovať | cs otázky padajú pre sk dvojčatá; zákaznícke balíky nemajú ovplyvňovať korpus | malá |
| 5 | **Logovať pri zahodení aj zhodnú otázku a podobnosť** | bez toho sa nedá zmerať zbytočné zahadzovanie | malá |
| 6 | Dobehnúť 19 `embedding_qa`, prepočítať 1 zastaraný embedding, opraviť cs riadok s anglickým textom | drobnosti | malá |
| 7 | Vektorový index (HNSW) až pri ~20 000 riadkoch | dnes 14–55 ms, netreba | malá, neskôr |

Vetvu otázka+odpoveď (`DEDUP_QA_EMBEDDING`, prah 0,90) zapínať netreba: z nájdených duplicít by ju prekročila len jedna (Jingle Bells 0,92); sudca (bod 2) je účinnejší.

## Čo sa overiť nedalo

- Počet zbytočne zahodených rôznych otázok priamo (logy nenesú zhodnú otázku — oprava 5).
- Či lokálny `.env` na mba pri generovaní zapína sudcu alebo QA vetvu (prístup k `.env` zamietnutý); v logoch sudca bežal len v niekoľkých behoch.
- Duplicity pod 0,70 v tom istom jazyku (nevzorkované) a ukrajinčina (žiadne dvojice nad 0,70, nevzorkovaná).
- Posúdenia sú jedného hodnotiteľa (agent), nie foundra.
