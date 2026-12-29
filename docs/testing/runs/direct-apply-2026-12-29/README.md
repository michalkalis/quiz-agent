# Prepis ozdobených otázok v hre (2026-12-29)

K úlohe #261 (priame, jednoduché otázky). Founder 2026-12-29 schválil prepísať všetky otázky, ktoré [audit](../direct-questions-2026-12-29/README.md) označil za ozdobené (3 116), a 12 zvukových. Všetko z predplatného, platené len vektory na vyhľadávanie (pod 1 cent).

| | počet |
|---|---|
| ozdobené podľa auditu | 3 116 |
| mimo: zvukové, už neschválené alebo po zmene textu v poriadku | 82 |
| **prepísané v hre** | **2 632** (en 800, sk 707, cs 699, uk 426) |
| ostáva pôvodný text | 402 (sk 151, cs 138, en 58, uk 55) |

Medián dĺžky prepísaných otázok klesol z 19 na 11 slov. Overenie v databáze: 2 632 zapísaných, 0 nesprávne, zadržané otázky sa nezmenili.

Prečo 402 ostalo po starom (`not-written.json`): návrh znenia neprešiel kontrolou 168, jazyková kontrola 108, istota pod 90 % bez konkrétnej chyby 64, kontrola faktov našla rozpor 33, nepodložené tvrdenie 23, zdroj na zozname zakázaných 6.

**Otvorené:** 33 otázok s rozporom vo faktoch je v hre so starým textom (pôvodne 84, po oprave podľa nálezov ich prešlo 42 a 9 má už len iný dôvod). Pri časti sa nález týka aj odpovede, časť nálezov je prehnane prísna. Rozhodne founder.

Preklady: 64 prepísaných anglických otázok malo uložený preklad. Zo 117 prekladov je 116 v novom znení schválených, 1 neprešiel. 12 zvukových otázok je zmenených aj s 24 prekladmi, ostávajú len v bete.

Postup (`run.sh`, `apply.sh`): `build.py` pracovný zoznam, `check_all.py` nezávislá kontrola a oprava znenia, `split.py` + `apply.sh shorten` zápis cez brány gates-v2, `repair.py` jedna oprava podľa nálezu a znova cez brány, `repair_facts.py` posledné kolo pre rozpory vo faktoch, `parents_tr.py` preklady, `rest/` otázky so zmeneným textom, `verify_written.py` kontrola databázy, `summary.py` súčet. Beh nad 2 hodiny sa preruší; zápis sa spustí znova a pokračuje od nezapísaných.
