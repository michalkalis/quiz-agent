# #269 — Emoji hádanky

**Triage:** enhancement · in-progress (founder schválil ukážky aj podobu 2026-12-30, od 2026-12-31 zapnuté pre betu, čaká skúška na telefóne)

## Čo to je

Niekoľko emoji zastupuje film, pesničku, knihu, mesto, štát, rozprávku alebo porekadlo a hráč háda čo. Komár, šípka, somár: „Robiť z komára somára“. Nápad foundera z 2026-12-30. Ostatné obrázkové otázky ostávajú odložené (rozhodnutie 2026-10-29).

## Rozhodnutia foundera (2026-12-30)

- **Kde:** aj v zmiešanom kvíze s hlasom. Trubbo obrázky najprv pomenuje a potom sa spýta („Komár, šípka, somár. Ktoré porekadlo je to?“), takže sa dá hrať aj bez pohľadu na displej. Zamietnuté: len vlastná kategória, len „Bez zvuku“.
- **Ukážky:** z 24 baví 21, tri „ujde“ (Brémy, Vojna a mier, Bez práce nie sú koláče) do hry nejdú.
- **Slovo „úslovie“** pri komárovi a mačke spochybnil. „Príslovie“ nesedí, lebo v nich nie je poučenie. Jazykovedci hovoria frazeologizmus, bežné kvízy porekadlo. Píšeme **porekadlo**.

Predpoklady, ktoré founder nemenil: najviac jedna z desiatich, nikdy prvá; nie vo vybraných kategóriách, denných výzvach, balíkoch, rodinnej časti, zdieľaných kvízoch ani v hre spolu.

## Pravidlá obsahu

- Jedna správna odpoveď. Príklad vyradenej: cesta a čert (Highway to Hell aj The Road to Hell).
- Píše sa v každom jazyku zvlášť, neprekladá sa. Hráč dostane len hádanky vo svojom jazyku.
- Hlas pomenuje, čo na obrázku je, a nepoužije slovo z odpovede, ak sa to dá (zub, nie slonovina). Niekedy sa tomu vyhnúť nedá (oriešok).
- Platí „priamo, bez ozdôb“ z `docs/PRODUCT.md`.

## Technický smer

- **Bez novej verzie appky.** Hádanka je obyčajná obrázková otázka (`type: image`, `image_subtype: emoji`), ktorú vedia zobraziť aj nainštalované verzie. Server posiela plnú adresu obrázka.
- **Obrázky** sú súčasťou servera (`app/emoji/pictures`), nakreslené z voľného písma Noto Color Emoji (OFL). Emoji od Apple nie: v roku 2018 odmietal hry, ktoré ich mali ako obsah.
- **Slová pre hlas** sú v `app/emoji/manifest.json` vedľa obrázkov. Text na obrazovke ostáva len otázka.
- **Výber:** samostatné žrebovanie ako pri zvukových otázkach (#267 — zvukové otázky), prepínač `emoji_questions_enabled`, predvolene vypnutý. App Store dostane len schválené.
- Bez zmeny databázy, bez platenej služby.

## Kroky

- [x] 269.1 Server: výber, prepínač, obrázky, pomenovanie hlasom, testy.
- [x] 269.2 Prvá várka: 21 slovenských hádaniek, nezávisle overené fakty ([`sk.json`](../testing/runs/emoji-puzzles-2026-12-30/sk.json)).
- [x] 269.3 Nasadené 2026-12-30, 21 hádaniek vložených ako `pending_review` (len beta) a prepínač zapnutý 2026-12-31 so súhlasom foundera. Ďalšie várky vkladať cez `import_questions_json.py --review-status pending_review`, ktorý dopočíta vektory: hádanka bez vektora zdrží alebo zhodí výber ďalšej otázky (overené na skúšobnom serveri).
- [ ] 269.4 Skúška v bete: ako vyzerá obrázok na karte vo svetlom a tmavom režime, ako znie pomenovanie, dá sa hrať v aute. Pozrieť aj dva nižšie obrázky (`sk-13`, `sk-21`). V cloude sa to overiť nedá.
- [ ] 269.5 Ďalšie hádanky po slovensky, potom české a anglické písané zvlášť.
- [ ] 269.6 Appka: popis obrázka pre čítačku obrazovky; čo hráč uvidí, keď sa obrázok nenačíta v tichom kvíze.
