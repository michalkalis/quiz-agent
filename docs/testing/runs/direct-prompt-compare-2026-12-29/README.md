# Staré a nové zadanie pre písanie otázok, porovnanie naslepo (2026-12-29)

K úlohe #261 (priame, jednoduché otázky). Founder 2026-12-29: pravidlo „priamo, bez ozdôb, nič nepravdivé“ ide do automatického písania, ak nové otázky nebudú horšie.

**Výsledok: nové zadanie nie je horšie a píše priamejšie, preto ide do prevádzky.** Rovnaké témy a modely, hodnotenie bez označenia, ktoré zadanie otázku napísalo. Všetko z predplatného, nič sa neimportovalo.

| | staré (118) | nové (119) |
|---|---|---|
| ozdobené otázky | 19 (16 %) | 9 (8 %) |
| dospelí: ozdobené | 11 z 95 | 4 z 96 |
| deti: ozdobené | 8 z 23 | 5 z 23 |
| priemerná dĺžka | 11,5 slova | 10,6 slova |
| zábavnosť: dobrá / v poriadku / slabá | 92 / 24 / 2 | 90 / 26 / 3 |
| kontrola faktov: neprešli | 1 | 2 |

- Vzorka je malá: rozdiel v zábavnosti a faktoch je v rámci náhody, menej ozdôb je zreteľné.
- Prvá verzia detského zadania ozdoby neubrala (10 z 24), lebo dovoľovala vetu pred otázkou. Druhá pýta jednu vetu a má príklad; v tabuľke je druhá. Prvý pokus sa do tabuľky neráta. Dĺžka detských otázok klesla zo 14,5 na 9,7 slova.
- Obe nové otázky, ktoré neprešli kontrolou faktov, padli na vysvetlení, nie na znení otázky. Takú otázku kontrola pri importe zadrží.
- Zadanie na skracovanie dostalo to isté pravidlo. Porovnanie ho nemeria; každý jeho text prechádza vlastnou kontrolou a bránami.

Súbory: `themes.py`, `gen.py`, `run.sh` (výroba), `prep.py`, `check.sh`, `judge.py` (hodnotenie), `result.py` (súčet), `results.json` (všetky otázky s hodnotením).
