# Oprava vysvetlení: skúška na stiahnutých otázkach z porovnania (2026-12-20)

Súvisí: #238 — brány kvality otázok. Founder 2026-12-20: chyba len vo vysvetlení nemá stiahnuť celú otázku.

**Vstup:** 19 otázok, ktoré kontrola faktov stiahla v porovnaní `checked-claims-238-2026-12-18` (obe skupiny). 15 z nich malo nález len vo vysvetlení, 4 aj v otázke alebo odpovedi (tie sa neopravujú).

**Postup:** sporné tvrdenia odstránené (Opus, len uberať), potom jazyková brána (sk/cs) a kontrola faktov celej otázky znova. Všetko z predplatného, nič platené, nič nezapísané do databázy.

| Výsledok | Počet |
|---|---|
| opravené a prešli kontrolou | 7 |
| oprava neprešla novou kontrolou faktov (zadržané s pôvodným textom) | 4 |
| oprava neprešla jazykovou bránou | 2 |
| nič na opravu (po odstránení by neostalo vysvetlenie) | 2 |

Podľa jazyka: cs 5 z 8, en 2 z 4, sk 1 z 3.

Všetkých 7 opráv je čisté ubratie vety alebo jej časti, žiadny nový fakt. Zadržané prípady sú opatrnosť kontroly (istota pod latkou 0,9, jeden nový nález voči výňatku zdroja), nie chyba opravy.

Súbory: `results.jsonl` (pred, po, nálezy, výsledok), `trial.py` (spustenie: `LLM_GATEWAY=session python trial.py <priečinok porovnania> <výstup>`).
