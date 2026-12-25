# #259 — Krátke možnosti pri otázkach s výberom

**Triage:** enhancement · ready
**Zdroj:** founder 2026-12-11 („to je moc čítania“, pri pohľade na testovaciu otázku so štyrmi dlhými možnosťami).

## Stav (merané v produkcii 2026-12-11)

694 schválených otázok s výberom. Najdlhšia možnosť má v polovici otázok do 11 znakov. 15 otázok (2 %) má možnosť dlhšiu než 40 znakov, žiadna dlhšiu než 60 (maximum 56). Dlhé vetné možnosti zo snímky sú testovacie dáta appky, nie reálna otázka.

## Cieľ

Možnosť sa dá prečítať jedným pohľadom a vypočuť bez straty pozornosti: krátke heslo, nie veta.

## Kroky

1. Pravidlo pri generovaní a kontrole kvality: možnosť najviac ~40 znakov, žiadne celé vety; otázka, ktorá to potrebuje, má byť otvorená alebo preformulovaná.
2. 15 existujúcich otázok nad 40 znakov prepísať alebo archivovať (vrátane prekladov).
3. Testovacia otázka appky s dlhými možnosťami ostáva ako záťažový test rozloženia; nie je to vzor obsahu.

## Hotovo, keď

Žiadna schválená otázka s výberom nemá možnosť nad limit a generovanie také otázky neprepustí.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [ ] **#259 — Krátke možnosti pri otázkach s výberom** (founder 2026-12-11) — pravidlo ~40 znakov pri generovaní a kontrole, 15 existujúcich otázok nad limit prepísať — [plán](../issues/issue-259-short-mcq-options.md)
