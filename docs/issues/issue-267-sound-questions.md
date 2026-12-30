# #267 — Zvukové otázky (vlastné a voľné zvuky)

**Triage:** enhancement · in-progress (founder vybral podobu 2026-12-26, server aj appka hotové, nasleduje obsah a zoznam autorov)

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
- Ukážka má najviac 12 sekúnd.
- Znenie nesmie prezradiť to, čo má byť počuť.
- Pýtať sa priamo, bez ozdôb a bez nepravdivých tvrdení (founder 2026-12-29, `docs/PRODUCT.md`): „Ktorá mačkovitá šelma vydáva tento zvuk?“, nie „Znie to, akoby niekto pílil drevo“.
- Syntetický zvuk skutočnej veci musí niekto vypočuť. Siréna striedala dva tóny (435 a 580 Hz) a tým prekryla pokles výšky, o ktorý v otázke išlo.

## Navrhnuté správanie

1. Trubbo prečíta otázku, zaznie ukážka, začne bežný čas na premýšľanie. Pri výbere z možností: otázka, možnosti, ukážka (zvuk zaznie tesne pred odpoveďou).
2. „Zopakuj“ prehrá otázku aj ukážku, tlačidlo „Prehraj zvuk“ len ukážku, kedykoľvek (founder: samostatne od otázky).
3. Keď sa zvuk nenačíta, otázka sa vymení a nepočíta sa ako chyba.
4. Autor a licencia sa ukážu až po odpovedi (pred ňou by mohli prezradiť odpoveď), spolu so súhrnným zoznamom v nastaveniach.
5. Najviac jedna zvuková otázka z desiatich, nikdy nie prvá v kvíze.
6. Spočiatku nie vo vybraných kategóriách, dennej výzve, vlastných balíkoch, rodinnej sekcii, zdieľaných kvízoch ani v hre spolu.

## Rozhodnutia foundera (2026-12-26)

1. **Obrazovka:** len malé tlačidlo „Prehraj zvuk“ nad textom otázky, inak karta ako dnes.
2. **Výsledok:** zvuk sa dá pustiť znova ťuknutím, tlačidlo však decentnejšie než v návrhu (nie sivý panel s vlnou). Autor zvuku je malým písmom dole.
3. **Kde:** zmiešaný kvíz, najviac jedna z desiatich, **iba keď je zapnutý režim s hlasom**.
4. **„Bez zvuku“:** zvukové otázky hráč nedostane.
5. **Vlak** namiesto sirény: sedí, ide do prvej várky.
6. Nahrávku musí byť možné pustiť znova samostatne, bez otázky.

## Technický smer

- **Jedna nahrávka.** Server pripojí ukážku za prečítanú otázku a pošle ju cez existujúcu cestu zvuku otázky (`question_audio_response`). Appka tak nemení poradie zvuk → mikrofón, ktoré sa ladilo dlho, a CarPlay, opakovanie aj hra spolu idú tou istou cestou. Zamietnuté: druhý prehrávač v appke, lebo pridáva ďalšie miesto, kde sa môže prehrávanie zraziť s mikrofónom.
- **Samostatná adresa ukážky** v `media_url` pre ťuknutie na zvuk a kartu výsledku. Súbory sú súčasťou servera (`app/sounds/clips`), nie v externom úložisku: nemá čo vypadnúť a práva sú vedľa nich.
- **Staré verzie:** neznámy typ dekódujú ako text, takže by dostali otázku bez zmyslu. Server preto podá typ `audio` len appke, ktorá pri vytvorení kvízu pošle `include_sounds: true`, a len pri zapnutom prepínači `sound_questions_enabled`.
- **Hra spolu:** zatiaľ vypnuté, appka hosťa nemusí zvuk vedieť prehrať.
- **Práva v zozname pri súboroch** (`app/sounds/manifest.json`): autor, zdrojová stránka, licencia, úpravy, dátum overenia. Zvuk, ktorý v zozname nie je, server nepodá a otázku s ním nepoloží. Zmena databázy nie je potrebná.
- **Výber:** samostatné žrebovanie mimo bežného výberu. V každej desiatke otázok je jedna zvuková na náhodnom mieste, nikdy nie prvá, takže nikdy nejdú dve po sebe.
- **Vypnutie jedného zvuku** do hodiny: archivovať otázku alebo vypnúť prepínač; súbor zmizne pri ďalšom nasadení, telefón si ho pamätá najviac hodinu.

## Kroky

- [x] 267.1 Server: práva, výber, strop, spojenie hlasu s ukážkou, prepínač, samostatná adresa ukážky. V produkcii od 2026-12-27, prepínač `sound_questions_enabled` zapnutý (súhlas foundera). Otázky sú `pending_review`, takže App Store ich nedostane.
- [x] 267.2 Appka: tlačidlo „Prehraj zvuk“ pri otázke (aj s možnosťami) a tichšie pri výsledku, autor a licencia pod zdrojom výsledku, výmena otázky, ktorej zvuk sa nenačíta. `include_sounds` ide len zo zmiešaného kvízu, ktorý appka číta nahlas (nie „Bez zvuku“, nie stlmený). Udalosti `sound_clip_played`, `sound_question_replaced`. Scenár RS-58.
- [x] 267.2b Pred betou: súhrnný zoznam autorov zvukov v nastaveniach (bod 4 vyššie). Autor je dnes len na karte výsledku, takže po preskočení otázky a v kvíze s odpoveďami až na konci ho hráč nevidí. Server: `GET /api/v1/sound-credits`. Appka: Nastavenia, časť O aplikácii, „Autori zvukov“; ťuknutie otvorí stránku zdroja, čakanie, zlyhanie a prázdny zoznam majú vlastný stav. Scenár RS-59.
- [ ] 267.3 Obsah: 15 ukážok je na serveri (5 zvierat, 9 obľúbených, vlak), doplniť na asi 20. Veža s hodinami je skrátená na tri hodiny, aby mala do 12 sekúnd. Znenia, overenie faktov, preklady (otázky viazané na jazyk len tam, kde sedia), slepé hodnotenie obťažnosti.
  - 2026-12-27: 15 otázok prešlo nezávislým overením faktov (dve znenia opravené: abeceda, hoboj). Súbor na vloženie: `docs/testing/runs/sound-questions-2026-12-27/en.json`, slovenské znenia v `sk-reference.json`. Founder schválil nasadenie servera, vloženie len pre betu a zapnutie prepínača. Chýba asi 5 zvukov (Wikimedia zatiaľ odmieta sťahovanie).
  - 2026-12-27: všetkých 15 je v produkcii ako `pending_review` (len beta), preklady sk a cs schválila automatická kontrola (15 z 15 v oboch). Ukrajinčina sa neprekladá, tam sa hrajú len otázky písané priamo po ukrajinsky. Identifikátory: `ids.txt` v tom istom priečinku.
  - 2026-12-29: founder chcel pesničky. Hodnotil 7 podôb: **baví** stará voľná predloha známeho hitu (Elvis, Maroon 5) a známa pesnička zahraná v inej nálade; **ujde** dve pesničky naraz a pesnička o zvierati; **nuda** počítanie chýbajúcich tónov. Hity prerozprávané slovami bez zvuku zamietol (ťažké a nudné), k hitom sa má ísť zvukom. Tri obľúbené (clip-16 až 18) prešli nezávislým overením faktov a práv a od 2026-12-29 sú v produkcii ako `pending_review` (len beta), preklady sk a cs schválené 3 z 3: `docs/testing/runs/sound-questions-2026-12-29/`.
  - Pravidlo pre melódie: autori mŕtvi viac ako 70 rokov alebo ľudová pieseň, v USA vydané pred rokom 1931, vlastné prevedenie. Pri predlohe hitu sa noty berú len zo starej skladby, nikdy z hitu. Prerobené chránené hity nie: treba súhlas vydavateľa pri každej piesni. Melódiu Tetrisu nepoužiť (zvuková ochranná známka pre hry).
  - 2026-12-29, druhé kolo (zvuk veci z názvu hitu, napríklad dážď pre Umbrella): founder zamietol celé, nevidel v otázkach zmysel. Nenavrhovať znova. Z ciest k hitom ostávajú len staré voľné predlohy. Znenia clip-16 až 18 sú skrátené na priamu otázku bez vsuviek a bez tvrdení, ktoré nie sú pravda; founder ich schválil 2026-12-29.
  - 2026-12-29: 12 skorších zvukových otázok má v hre priame znenie aj s prekladmi (schválil founder), ostávajú len v bete. Texty: `docs/testing/runs/direct-apply-2026-12-29/sounds.py`.
  - 2026-12-30: zo skúšky verných zvukov (267.5) founder vypočul skutočné nahrávky a schválil do bety modem (clip-19) a Geigerov prístroj (clip-20). Nahrávku písacieho stroja zamietol, zvuk mu nesedí, otázku nenavrhovať znova. Obe prešli nezávislým overením faktov a práv, súbory: `docs/testing/runs/sound-questions-2026-12-30/`. V produkcii od 2026-12-30 ako čakajúce na schválenie, teda len v bete; slovenský aj český preklad majú obe. Anglické znenie o modeme sa pýta na sieť („which network“), lebo na voľnejšiu otázku by sedela aj telefónna linka.
- [ ] 267.4 Beta: founder skúša v telefóne aj v aute cez Bluetooth, kde môže byť zvuk pri zapnutom mikrofóne horší. Až potom App Store.
- [x] 267.5 Skúška verných vygenerovaných zvukov (founder schválil 2026-12-30): 6 otázok, pri ktorých zvuk z kódu nestačí. Návrh, zadania a podmienky: [`sound-fidelity-2026-12-30`](../testing/runs/sound-fidelity-2026-12-30/README.md). Len na vypočutie, do hry nejde nič. Founder spoznal 6 zo 6 a bavili ho 4; pri prístrojoch počul nepresnosti, preto má prednosť skutočná voľná nahrávka (modem, písací stroj a Geigerov prístroj sú nájdené). Detsky ľahké otázky (štrkáč, stolný tenis) nezaraďovať. Pred hrou treba vyriešiť licenciu: podmienky ElevenLabs zakazujú sprístupniť vygenerovaný zvuk ako samostatný súbor, čo naše tlačidlo „Prehraj zvuk“ robí.

**Strop:** 100 000 kreditov ElevenLabs na generované zvuky k zvukovým otázkam (skúška 267.5 aj ďalšie zvuky). Founder 2026-12-30 schválil použitie kreditov a vyšší limit, lebo ich kryje grant; sumu určil agent. Z grantu ostáva asi 32,6 milióna kreditov do 2027-11-12.

**Peniaze:** nič nad rámec stropu. Hlas otázky ide cez dnešné čítanie, platené zdroje zvukov nie sú potrebné.
