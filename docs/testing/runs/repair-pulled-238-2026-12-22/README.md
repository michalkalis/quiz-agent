# Oprava otázok stiahnutých kontrolou faktov (2026-12-22)

Súvisí: #238 — brány kvality otázok. Founder 2026-12-22: „oprav tie otázky, používaj tokeny priamo z predplatného“.

**Vstup:** 746 otázok, ktoré kontrola faktov z predplatného stiahla 2026-12-08. 527 malo nález len vo vysvetlení (en 159, sk 168, cs 200) a išli do opravy. 219 má chybu v otázke alebo odpovedi a ostávajú stiahnuté.

**Postup:** `scripts/repair_pulled_explanations.py` (PR #1304). Sporné tvrdenie odstránené, potom poistky schválenia a celé brány na novom texte; zapísané len to, čo prešlo. Všetko z predplatného (Opus), žiadne platené volanie, žiadna platená vzorka.

| | en | sk | cs | spolu |
|---|---|---|---|---|
| opravené a späť v hre | 117 | 74 | 109 | **300** |
| oprava neprešla bránami (ostáva stiahnuté, text nezmenený) | 34 | 86 | 83 | 203 |
| nič na opravu (po odstránení by neostalo vysvetlenie) | 5 | 8 | 8 | 21 |
| zastavila staršia poistka (znenie otázky, dĺžka vysvetlenia) | 3 | 0 | 0 | 3 |

Prečo neprešli bránami (203): jazyková brána sk/cs 89 (staré otázky ju pred schválením nikdy nemali; nález je spravidla v otázke, nie v oprave), kontrola faktov našla ďalší nález 75, istota pod latkou alebo zdroj nedostupný 35, zakázaný druh zdroja 3, kontrola nedobehla 1.

**Overené v databáze po behu:** 300 otázok `approved` so záznamom `explanation_repair_238`, pri všetkých odtlačok schválenia sedí s uloženým textom. Zo 746 stiahnutých je 300 späť v hre, 446 ostáva stiahnutých. Schválených otázok spolu 8 187.

**Preklady:** 37 schválených sk/cs prekladov opravených anglických otázok je `stale` (niesli pôvodné vysvetlenie so sporným tvrdením) a čakajú na nový preklad.

Súbory: `work-<jazyk>.jsonl` (pred, po, nálezy, výsledok, dôvod), `run.sh`.
