# #267 — Zvukové otázky (vlastné a voľné zvuky)

**Triage:** enhancement · needs-info (návrh podoby v appke čaká na výber foundera; dovtedy sa nič neprogramuje)

## Smer

Founder 2026-12-26 po vypočutí 23 skúšobných ukážok: **pokračovať**, najprv návrh, potom programovanie. Tým sa znovu otvára časť bodu „music clips in questions“ v `docs/PRODUCT.md`: povolené sú vlastné a voľné zvuky. Ukážky skutočných piesní ostávajú zamietnuté (#183 — hudobné otázky).

Práva: [právny prieskum obrázkov a zvukov](../research/image-audio-questions-legal-2026-12-26.md). Otázka bez uloženého zdroja, autora, licencie, verzie licencie a dátumu overenia sa nevydá.

## Čo ukázala skúška

| Skupina | Baví | Ujde | Nuda | Poznámka |
|---|---|---|---|---|
| Skutočné zvieratá (5) | 5 | 0 | 0 | somárske tučniaky, gepard, veľryba, jaguár, sliepka |
| Vlastné zvuky a melódie (18) | 9 | 5 | 3 | jedna (siréna) znela nesprávne |

**Pravidlá obsahu z hodnotení:**

- Vyhráva zvuk, z ktorého sa odpoveď dá vypočuť, spočítať alebo vydedukovať (veža s hodinami, morzeovka, koleda odzadu, jaguár ako píla).
- Prehráva vedomosť o skladbe, ktorú zvuk len sprevádza (Pre Elišku na Taiwane, kankán, Good Morning to All: „ťažké vedieť odpoveď“).
- Test pri písaní: keby zvuk chýbal, bola by otázka horšia alebo nezodpovedateľná? Ak nie, je to textová otázka.
- Ukážka má najviac 10 sekúnd.
- Znenie nesmie prezradiť to, čo má byť počuť.
- Syntetický zvuk skutočnej veci musí niekto vypočuť. Siréna striedala dva tóny (435 a 580 Hz) a tým prekryla pokles výšky, o ktorý v otázke išlo.

## Navrhnuté správanie

1. Trubbo prečíta otázku, zaznie ukážka, začne bežný čas na premýšľanie. Pri výbere z možností: otázka, ukážka, možnosti.
2. „Zopakuj“ prehrá otázku aj ukážku, ťuknutie na zvuk len ukážku.
3. Keď sa zvuk nenačíta, otázka sa vymení a nepočíta sa ako chyba.
4. Autor a licencia sa ukážu až po odpovedi (pred ňou by mohli prezradiť odpoveď), spolu so súhrnným zoznamom v nastaveniach.
5. Najviac jedna zvuková otázka z desiatich, nikdy nie prvá v kvíze.
6. Spočiatku nie v dennej výzve, vlastných balíkoch, rodinnej sekcii ani zdieľaných kvízoch.

## Čaká na foundera

Obrazovka počas prehrávania (vlna / veľké tlačidlo / malé tlačidlo) · prehratie zvuku pri výsledku · zmiešaný kvíz alebo vlastná kategória · správanie pri „Bez zvuku“ · nová ukážka s vlakom namiesto sirény. Odporúčanie: vlna, áno, zmiešaný kvíz, v tichu nepodávať.

## Technický smer

- **Jedna nahrávka.** Server pripojí ukážku za prečítanú otázku a pošle ju cez existujúcu cestu zvuku otázky (`question_audio_response`). Appka tak nemení poradie zvuk → mikrofón, ktoré sa ladilo dlho, a CarPlay, opakovanie aj hra spolu idú tou istou cestou. Zamietnuté: druhý prehrávač v appke, lebo pridáva ďalšie miesto, kde sa môže prehrávanie zraziť s mikrofónom.
- **Samostatná adresa ukážky** v `media_url` pre ťuknutie na zvuk a kartu výsledku. Typ `audio` server v modeli už má, appka zatiaľ nie.
- **Staré verzie:** neznámy typ dekódujú ako text, takže by dostali otázku bez zmyslu. Server preto podá typ `audio` len appke, ktorá pri vytvorení kvízu ohlási novú schopnosť (rovnaký vzor ako `option-labels`), a pre istotu aj prepínač na serveri.
- **Hra spolu:** podať len vtedy, keď schopnosť ohlásia všetky telefóny v miestnosti. Zvuk hrá ako doteraz hlas otázky.
- **Práva v databáze:** nové polia pre autora, zdrojovú stránku, licenciu s verziou, úpravy a dátum overenia. Bez nich otázka neprejde schválením.
- **Vypnutie jedného zvuku** do hodiny: archivovať otázku a zmazať súbor z úložiska aj z vyrovnávacej pamäte servera.

## Kroky (po výbere foundera)

- [ ] 267.1 Server: polia práv, výber podľa schopnosti, strop na kvíz, spojenie hlasu s ukážkou, prepínač. Testy: stará appka typ `audio` nikdy nedostane, chýbajúca ukážka otázku vymení.
- [ ] 267.2 Appka: karta s vlnou, prehratie ťuknutím, autor pri výsledku, výmena pri chybe. Testy na pomalé, chybné a prerušené sťahovanie. Udalosť pre štatistiky v tom istom PR. Potrebuje Mac.
- [ ] 267.3 Obsah: asi 20 otázok v štýle obľúbených, overenie faktov, preklady (otázky viazané na jazyk len tam, kde sedia), slepé hodnotenie obťažnosti.
- [ ] 267.4 Beta: founder skúša v telefóne aj v aute cez Bluetooth, kde môže byť zvuk pri zapnutom mikrofóne horší. Až potom App Store.

**Peniaze:** zatiaľ nič. Hlas otázky ide cez dnešné čítanie, platené zdroje zvukov nie sú potrebné.
