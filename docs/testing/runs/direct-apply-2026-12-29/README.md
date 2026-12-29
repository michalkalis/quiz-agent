# Prepis ozdobených otázok v hre (2026-12-29)

K úlohe #261 (priame, jednoduché otázky). Founder 2026-12-29 schválil prepísať všetky otázky, ktoré [audit](../direct-questions-2026-12-29/README.md) označil za ozdobené (3 116), a 12 zvukových. Všetko z predplatného, platené len vektory na vyhľadávanie (pod 1 cent).

| | počet |
|---|---|
| ozdobené podľa auditu | 3 116 |
| mimo: zvukové, už neschválené alebo po zmene textu v poriadku | 82 |
| **prepísané v hre** | **2 590** (en 790, cs 690, sk 690, uk 420) |
| ostáva pôvodný text | 444 (sk 168, cs 147, en 68, uk 61) |

Medián dĺžky prepísaných otázok klesol z 19 na 11 slov. Overenie v databáze: 2 590 zapísaných, 0 nesprávne, zadržané otázky sa nezmenili.

Prečo 444 ostalo po starom (`not-written.json`): návrh znenia neprešiel kontrolou 168, jazyková kontrola 103, kontrola faktov našla rozpor 84, istota pod 90 % bez konkrétnej chyby 62, nepodložené tvrdenie 21, zdroj na zozname zakázaných 6.

**Otvorené:** 84 otázok s rozporom vo faktoch je v hre so starým textom. Asi pri 16 sa nález týka aj odpovede, zvyšok je detail vo vysvetlení alebo v úvode otázky; časť nálezov je prehnane prísna. Rozhodne founder.

Preklady: 60 anglických otázok malo uložený preklad. Zo 110 prekladov je 109 v novom znení schválených, 1 neprešiel. 12 zvukových otázok je zmenených aj s 24 prekladmi, ostávajú len v bete.

Postup (`run.sh`, `apply.sh`): `build.py` pracovný zoznam, `check_all.py` nezávislá kontrola a oprava znenia, `split.py` + `apply.sh shorten` zápis cez brány gates-v2, `repair.py` jedna oprava podľa nálezu a znova cez brány, `parents_tr.py` preklady, `rest/` otázky so zmeneným textom, `verify_written.py` kontrola databázy, `summary.py` súčet. Beh nad 2 hodiny sa preruší; zápis sa spustí znova a pokračuje od nezapísaných.
