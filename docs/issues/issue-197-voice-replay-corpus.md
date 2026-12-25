# #197 — Nahrávky odpovedí z auta → automatické testy celej hlasovej cesty

**Triage:** enhancement · waiting
**Status:** 2026-12-25: sľúbené automatické mazanie po 12 mesiacoch ešte neexistuje. Označovanie a prehrávanie nahrávok prevzala #262 (testovanie hlasu z nahrávok). Predošlé označenie: enhancement · ready
**Založené:** 2026-10-10 (founder pri #196 — AI volania na priame Anthropic API: „mali by sme zbierať tie hlasové nahrávky, aj so zvukom auta… aby si aj ty mohol automatizovane testovať“; voľba: automaticky na náš server)

## Cieľ

Každá zmena rozpoznávania reči (STT), vyhodnocovania odpovedí alebo povelov sa dá automaticky overiť na **skutočných nahrávkach founderových odpovedí z auta**: nahrávka → STT → parser/grader → porovnanie s očakávaným výsledkom. Žiadne ručné exporty.

## Rozhodnutia foundera (2026-10-10)

- Nahrávky idú **automaticky na náš server**, len keď je zapnutý prepínač (len TestFlight/debug build, len founder).
- Pri nahrávkach, kde sa appka mýlila, founder len rýchlo potvrdí správny výsledok.

## Čo už existuje (#184 — prepis odpovedí po nahratí + detekcia ticha)

- iOS: Settings › voice diagnostics › „Save answer recordings“ (default OFF, len TF/debug) — surový 16 kHz WAV + sidecar JSON (jazyk, vstup/výstup, voice processing, conditioning, dĺžka, prepis), lokálne, export cez Súbory.
- `scripts/stt_compare.py` — WER porovnanie STT providerov nad exportovaným priečinkom.

## Tracky

- [x] **197.1 — HOTOVÉ 2026-10-10 (PR #334, quiz-agent nasadený, migrácia `0011_voice_samples`) — kontext k nahrávke (iOS):** sidecar doplniť o session/question id, typ otázky (MCQ/otvorená), čo appka rozhodla (verdikt, rozpoznaný povel), čas od začiatku otázky. Bez PII navyše (founder-only). **Nedodané:** čas od začiatku otázky (sidecar ho nemá; pre replay nie je nutný, doplniť len ak bude treba merať reakčný čas).
- [x] **197.2 — HOTOVÉ 2026-10-10 (PR #334, quiz-agent nasadený, migrácia `0011_voice_samples`) — upload (iOS + quiz-agent):** pri zapnutom prepínači po odoslaní odpovede upload WAV + sidecar na nový endpoint (autentifikovaný, len pre účty s diagnostikou / allowlist founder); server uloží do privátneho R2 bucketu (`voice-samples/…`) + riadok v DB (metadáta, `label` = null). Fail-soft: upload nikdy nespomalí ani nezablokuje hru.
- [ ] **197.3 — označovanie:** malá stránka (vzor: rating web) so zoznamom nahrávok, kde appka verdikt pravdepodobne pokazila (STT ≠ správna odpoveď, „zle“ pri vysokej podobnosti…); founder klikne správny výsledok / prepis. Ostatné sa berú ako správne podľa appky.
- [x] **197.4 — HOTOVÉ 2026-10-10 (PR #334, quiz-agent nasadený, migrácia `0011_voice_samples`) — replay testy:** skript (rozšírenie `stt_compare.py`) prehrá označené nahrávky celou cestou s aktuálnym kódom/modelmi → presnosť STT, verdiktu a povelov, chyby „správne označené ako zle“; výstup markdown do `docs/testing/runs/`. Spúšťať pri každej zmene STT/grader/parser modelu (#196 kroky 3–5).
- [ ] **197.5 — TF build na požiadanie foundera** → jazda s prepínačom ON → prvý replay report.
- [ ] **197.6 — detekcia ticha na dátach:** founder 2026-10-10: „príliš citlivá, nerozpozná, kedy som prestal hovoriť“. Sentry: 7/40 odpovedí na 15 s strope, hluk počítaný ako reč. (a) log zastavenia + čas začiatku/konca reči, (b) diagnostická nahrávka +3 s po zastavení, (c) replay detektora na nahrávkach + porovnanie alternatív (prahy, modelový VAD); zmena len s dátami. Rešerš: `docs/research/stt-eval-harness-2026-10-10.md`.

**Stav 2026-10-10:** (a) HOTOVÉ — `firstSpeechMs` / `lastSpeechEndMs` v Sentry logu aj sidecare (PR #346). Medzitým strop nahrávania 15 → 8 s (PR #347, founder). (b) +3 s po zastavení VYPUSTENÉ — sťažnosť je neskoré zastavenie, na to stačí nahrávka po zastavenie; zbytočný zásah do životného cyklu mikrofónu. (c) čaká na nahrávky (R2 bucket + TF build + jazda).

- [x] **197.7 — NASADENÉ 2026-10-10 (PR #352, `VOICE_SAMPLE_UPLOAD_MODE=consented`, zásady na /legal/privacy; prvé nahrávky s ďalším TF buildom) — nahrávky od všetkých beta testerov (founder 2026-10-10):** jednorazová otázka súhlasu na Home pred prvým kvízom (len TF/debug; App Store sa nepýta, nenahráva, neposiela), prepínač „Send answer recordings“ v Nastaveniach; server `VOICE_SAMPLE_UPLOAD_MODE=allowlist|consented` (default allowlist) + `VOICE_SAMPLE_DAILY_CAP` (default 300/deň); iOS zahodí nahrávku pri trvalom 4xx; zásady ochrany súkromia (sk/cs/en) doplnené. **Open:** žiadne; mazanie po 12 mesiacoch = 197.8.

- [ ] **197.8 — automatické mazanie nahrávok po 12 mesiacoch** (sľúbené v zásadach ochrany súkromia, PR #352): denný job zmaže riadky `voice_samples` + R2 objekty staršie ako 12 mesiacov. Termín: pred 2027-10.

**Stav 2026-10-10:** allowlist `VOICE_SAMPLE_UPLOAD_USER_IDS` nastavený; privátny R2 bucket `trubbo-voice-samples` (Cloudflare účet michal.kalis@gmail.com, východná Európa) + token scoped na bucket nastavené na quiz-agent-api. Bezpečnostný review: 4 nálezy opravené.

**Hotovo** = po jazde sú nahrávky na serveri bez ručného exportu, founder označil chybné prípady a replay skript vypíše tabuľku presnosti na nich.

Náklady: úložisko R2 zanedbateľné; replay beh = STT + Haiku 5.5 (~centy na desiatky nahrávok, Max kredit / ElevenLabs).

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#197 — Nahrávky z auta → automatické testy hlasovej cesty** (founder 2026-10-10) — pri zapnutom prepínači appka posiela nahrávky odpovedí aj s kontextom na server, founder označí chyby, replay skript overí STT + vyhodnotenie + povely pri každej zmene modelu — 197.1/.2/.4 nasadené 2026-10-10 (PR #334); open = founder R2 bucket + token, TF build na požiadanie, 197.3 označovanie — [plan](../issues/issue-197-voice-replay-corpus.md)
