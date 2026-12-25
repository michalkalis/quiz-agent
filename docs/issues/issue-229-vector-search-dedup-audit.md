# #229 — Kontrola vyhľadávania otázok a duplicít (embeddingy)

**Triage:** enhancement · done
**Status:** 2026-12-25: nálezy 2026-12-02, opravy zlúčené a nasadené do 2026-12-05. Predošlé označenie: enhancement · ready-for-agent · Staršie: hotové 2026-12-02 — zistenia: [vector-search-dedup-audit-2026-12-02](../research/vector-search-dedup-audit-2026-12-02.md); opravy ako samostatné úlohy čakajú na foundra
**Založené:** 2026-11-05 (founder)
**Súvisí:** #228 — vlastný balík vždy plný (doplnenie z knižnice stojí na podobnosti), #170 — coverage-driven dedup, ivfflat zrušený (PR #540), sudca rovnakého faktu zapnutý (PR #542), čistenie korpusu (PR #552)

## Cieľ

Founder: „rag/embedding databáza otázok a teda kontrola duplicít a celkovo ako funguje táto technológia u nás, či je dobre nastavená“. Výstup = zrozumiteľný prehľad, čo funguje, čo nie a čo opraviť; opravy ako samostatné úlohy.

## Čo preveriť

1. **Ako to funguje:** kde sa embeddingy vytvárajú (model, jazyk, z akého textu: otázka, odpoveď, obe), kde sa čítajú (výber otázok v hre, dedup pri generovaní, dedup pri importe, hotové balíky #225).
2. **Nastavenie:** index v Postgrese (po zrušení ivfflat: presné hľadanie, rýchlosť pri raste korpusu), prahy podobnosti a odkiaľ sa vzali, sk/cs/en (porovnáva sa naprieč jazykmi?).
3. **Kvalita dedup:** vzorka dvojíc tesne nad a pod prahom → koľko skutočných duplicít uniká a koľko rôznych otázok sa zbytočne zahodí. Sudca rovnakého faktu: koľko stojí a ako často mení výsledok.
4. **Pokrytie:** chýbajúce embeddingy, staré embeddingy po prepise textu otázky.
5. **Pre #228:** aký prah zhody je „fakt vysoký“ pre doplnenie z knižnice.

## Pravidlá
- Len čítanie produkcie; žiadne zmeny dát bez súhlasu.
- Výstup: krátky prehľad v chate (plus artefakt, ak treba niečo posúdiť), nie dlhý report.

## Úlohy
- [x] 229.1 mapa (1) + nastavenie (2)
- [x] 229.2 meranie dedup na vzorke (3, 4)
- [x] 229.3 návrh prahu pre #228 (5) + zoznam opráv → founder

## Opravy (founder 2026-12-04: „všetko: ten istý fakt aj dvojčatá medzi jazykmi, len nesmie to ovplyvniť generovanie“)
- [~] 229.4 oprava 2 — sudca „ten istý fakt?“ pri generovaní korpusu: zapnutý predvolene (`DEDUP_GRAYZONE_JUDGE=0` ho vypne), sudca teraz posúdi až 5 susedov v pásme 0,70–0,85 (nie len najbližšieho); výpadok sudcu = kandidát ostáva + hlasný log „judge unavailable“; rozpočet na beh 20 → 100 volaní. Archivované otázky nikdy neblokujú. Kód v PR (čaká na review), jednorazové prejdenie existujúcich dvojíc je samostatné.
- [~] 229.5 oprava 1 — medzijazykové dvojčatá: natívny sk/cs kandidát ide k sudcovi aj proti anglickému korpusu, proti každej anglickej otázke, ktorú hra sk/cs hráčovi vie podať v bežnej hre: korpusové (nie zákaznícke) živé riadky approved/pending, nie archivované a nie `language_dependent`; uložený preklad netreba, hra ich prekladá pri podávaní (len denná výzva vyžaduje uložený preklad; opravené 12-04, pôvodné pravidlo „len so živým prekladom“ bolo mylné) (rovnaká normalizovaná odpoveď + najbližší anglickí susedia s podobnosťou ≥ 0,50, spolu max 5 volaní). Opačná poistka (pri preklade en → sk/cs skontrolovať voči natívnym) NIE JE hotová, ale po oprave pravidla už nie je hlavná medzera (kandidát sa porovná s angličtinou ešte pred vložením): preklad je viackrokový skript (`translate_corpus.py` submit → ingest → verify) bez prístupu k sudcovi/embeddingom, nechcel som ho meniť násilím; sk↔cs sa nikdy neporovnáva; `DEDUP_CROSS_LANGUAGE=0` vypne. Zahodenie loguje id zhodnej otázky, podobnosť a pravidlo (aj oprava 5 z návrhu). Zákaznícke balíky nezmenené.
- [~] 229 oprava 3 — výber v hre: náhodný výber kandidátov s rovnakým podielom kategórií (bez pevnej vety), embeddingy len na „odlišná od posledných 3“, rovnaká kategória dvakrát po sebe sa vynecháva; všeobecný fond vrátane hry spolu a rodinného režimu (zámerne); vlastné balíky a denná výzva bez zmeny; PR fix/229-varied-start

## Existujúce duplicity (founder 2026-12-05, rozhodovacia stránka „Opravy siedmich otázok a existujúce duplicity“)

- [x] 20 duplicitných otázok v tom istom jazyku vyradených z hry (archivované: en 7, sk 10, cs 3).
- [x] Anglické dvojčatá slovenských a českých otázok skryté sk/cs hráčom: 158 anglických otázok dostalo `language_dependent = true`, ďalšie 2 dvojčatá ho už mali (hra ich potom sk/cs session nepodá, anglickým hráčom ostávajú). Príznak je tu použitý v širšom zmysle „nepodávať mimo angličtiny“, nie len pre slovné hračky.
- Zoznam id a návrat späť: `docs/testing/runs/dedup-pairs-229-2026-12-04/applied-2026-12-05.json`. Dvojice posudzoval jeden čitateľ (agent), nie founder.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [x] **#229 — Kontrola vyhľadávania otázok a duplicít** (founder 2026-11-05, hotové 2026-12-02) — ~25 duplicít v jazyku + 18 % sk/cs s en dvojčaťom uniká; výber v hre skreslený; prah pre #228 navrhnutý; 7 opráv čaká na foundra — [zistenia](../research/vector-search-dedup-audit-2026-12-02.md) · [plán](../issues/issue-229-vector-search-dedup-audit.md)
