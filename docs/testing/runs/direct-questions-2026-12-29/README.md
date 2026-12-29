# #261 — priame, jednoduché otázky: priamo, bez ozdôb (audit 2026-12-29)

Pravidlo foundera z 2026-12-29 (`docs/PRODUCT.md`, časť Questions) oproti otázkam v hre. **Len čítanie, v hre sa nič nezmenilo; zmena čaká na súhlas foundera.** Beží na predplatnom.

Prejdených 11 498 schválených otázok (en, sk, cs, uk, aj detské) a 15 zvukových z bety.

| | otázky |
|---|---|
| priame, netreba nič meniť | 6 602 |
| majú údaj navyše, ale bez neho by nemali jednu odpoveď alebo by sa im nedalo rozumieť | 1 795 |
| ozdobená celá časť vety alebo veta | 2 594 |
| ozdobené jedno až tri slová („slávny“, „legendárny“) | 522 |

Nezávislá kontrola navrhnutých znení (zadanie na overenie skrátených otázok, náhodných 208): prešlo 182, neprešlo 26. Zachytila aj údaj, ktorý ozdobou nie je: bez hodín s kukučkou má otázka o vtákovi, ktorý znáša vajcia do cudzích hniezd, viac správnych odpovedí.

Skripty: `snap.py` (čítanie z databázy), `scan.py` (triedenie a návrh znenia), `check.py` (kontrola).

## Zvukové otázky: navrhnuté znenia

| teraz | priamo |
|---|---|
| It sounds as if someone were sawing wood in a South American rainforest. It is a spotted big cat. Which one? | Which South American big cat makes this sound? |
| It sounds like a donkey, but it wears a tailcoat and swims very well. What is it? | Which bird makes this sound? |
| This is how the fastest animal on land chirps. Which animal is it? | Which big cat makes this sound? |
| The song of this animal is flying through space on the golden record of the Voyager probes. Who is singing? | Which animal is singing? |
| This hen is telling the whole yard what she has just done. What was it? | What has this hen just done? |
| Old Nokia phones beeped like this. In Morse code they were saying what had just arrived. What was it? | What did this old Nokia beep say in Morse code? |
| If you count how fast a cricket chirps, you can estimate something you have a device for at home. What is it? | What can you estimate from how fast a cricket chirps? |
| You are standing by the tracks and the train blows the same horn all the time. Why did the tone drop halfway? | Why did the tone of this train's horn drop? |
| Grieg could not stand this piece of his, now famous. What did he say it reeks of? | What did Grieg say this piece of his reeks of? |
| What does the musician never do while playing this strange instrument? | What does the musician never do while playing this instrument? |
| English speaking children sing about a little star to this tune. Which 26 things do they also learn by heart with it? | Which 26 things do English speaking children learn to this tune? |
| Before a concert the orchestra usually tunes to one instrument. Which one plays the first note? | Which instrument does the orchestra tune to before a concert? |

Bez zmeny: veža s hodinami, koleda odzadu, diabolský súzvuk.

## Navrhnutý text do zadaní (generovanie, detské zadanie, skracovanie)

Nahradí „about one in five a short context for variety“. Podľa `docs/PRODUCT.md` potrebuje slepé porovnanie a súhlas foundera.

> **Ask directly, without decoration.** Ask the thing itself in one plain sentence. Leave out comparisons and "as if" images, mood words ("legendary", "surprisingly"), scenes, second facts, teasers and talking to the player. Not: "It sounds as if someone were sawing wood. Which big cat is it?" Instead: "Which big cat makes this sound?"
> Every sentence in the question is literally true; no figurative claims ("this singer advises you to…").
> Keep a detail only when the question would otherwise have more than one right answer or could not be understood. Test: take it out. If the same one answer is still right, leave it out; put it in the explanation if it is worth knowing.
