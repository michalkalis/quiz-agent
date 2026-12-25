# #258 — Tieňové porovnanie rozpoznávania odpovedí OpenAI a ElevenLabs v bete

**Triage:** enhancement · in-progress
**Status:** 2026-12-25: hotové a tebou schválené (texty 30 dní). Treba zapnúť na serveri a pri asi 1 000 odpovediach vyhodnotiť. Predošlé označenie: enhancement · in-progress (krok 1 v PR, vypnuté; krok 2 = vyhodnocovací skript)
**Zdroj:** founder 2026-12-10.
**Nadväzuje:** #208 (Scribe preč z hlavnej cesty), náhradné rozpoznanie Scribe pri prázdnom prepise a pri výpadku OpenAI (2026-12-07 a 12-10), #207.13 (rozpočet ElevenLabs).

## Cieľ

Na skutočných odpovediach testerov zistiť, či ElevenLabs Scribe môže nahradiť OpenAI pri rozpoznávaní hovorenej odpovede bez straty kvality. Hra sa nemení: odpoveď rozpoznáva OpenAI ako dnes, Scribe dostane tú istú nahrávku na pozadí a dvojica sa uloží.

## Návrh (krok 1, tento PR)

- **Háčik:** `transcribe_and_submit` (`app/api/routes/voice.py`) po vyhodnotení odpovede len zaradí úlohu; nahrávka sa číta, len keď prejde brána. Hra spolu mimo rozsahu.
- **Fronta:** `app/voice/stt_shadow.py`, `asyncio.Queue(50)` a jeden pracovník v `main.py` lifespan. Plná fronta = zahodiť a počítať. Volania po jednom, tvrdý `wait_for` limit. Každé zlyhanie = `scribe_status` v riadku, nikdy výnimka, opakovanie ani upozornenie. Pri vypnutí servera sa fronta zahodí.
- **Scribe:** jedna funkcia `scribe_transcribe` (`app/voice/scribe.py`) pre náhradné rozpoznanie aj tieň. Keď náhradné rozpoznanie už Scribe na odpoveď použilo, druhé volanie nie je: uloží sa jeho výsledok so `scribe_source='fallback'`.
- **Brána:** kanál sedenia testflight, náhodný výber na každú odpoveď, vlastný denný strop kreditov (`usage_counters`, metrika `stt_shadow_credits:<dátum>`, odhad 1 kredit za začatú sekundu, neoverené) a stop vždy, keď je minutý globálny denný rozpočet ElevenLabs. Nikdy neuberá hlasu otázok ani náhradnému rozpoznaniu.
- **Tabuľka:** `stt_shadow_pairs` (migrácia `0031_stt_shadow_pairs`, len pridanie). Stavy: ok, empty, timeout, error, budget_global, budget_shadow (zahodené pri plnej fronte sa len počítajú v logu, riadok nevzniká).
- **Súkromie:** texty len betatesterov; pracovník raz za hodinu vynuluje `openai_text`/`scribe_text` po 30 dňoch (verdikty a časy ostávajú). Logy len dĺžky a stav (#193). Zmazanie účtu maže riadky, export údajov ich obsahuje (`answer_recognition_pairs`).
- **Analytika ani upozornenia:** žiadne. Jeden INFO riadok na výsledok.

## Prepínače

Zapnuté len keď platí oboje:
- env `STT_SHADOW_ENABLED=true` (ďalšie: `STT_SHADOW_MODEL_ID` scribe_v3, `STT_SHADOW_KEYTERMS` false, `STT_SHADOW_TIMEOUT_S` 8, `STT_SHADOW_SAMPLE_RATE` 1.0, `STT_SHADOW_DAILY_CREDITS` 1500, `STT_SHADOW_TEXT_RETENTION_DAYS` 30),
- prepínač `stt_shadow_enabled` v `app_switches` (predvolene vypnutý, mení sa cez `PUT /admin/app-switches` bez reštartu).

## Vyhodnotenie (krok 2, ďalší PR)

`scripts/stt_shadow_report.py` doplní verdikty Scribe (rovnaký normalizovaný text → skopíruje verdikt OpenAI; inak znova spustí skutočný vyhodnocovač, jedno lacné volanie LLM) a vypíše párovú tabuľku, presný McNemarov test, rozpad podľa jazyka, podiel prázdnych prepisov a latenciu.

Rozhodnutie pri ~1000 párových odpovediach, z toho ≥ 300 sk a ≥ 300 en a ≥ 30 nezhodných. Prepnúť len ak horná hranica náskoku OpenAI < 2 body a podiel prázdnych prepisov Scribe nie je horší.

## Rozhodnutie

- Founder 2026-12-10: yes, testers' recognised answer texts may be kept 30 days. (Beta description in `store_copy.json` says so.)

## Postup

| Krok | Čo | Stav |
|---|---|---|
| 258.1 | Tieň, tabuľka, prepínače, súkromie (tento PR) | v PR, vypnuté |
| 258.2 | Vyhodnocovací skript (`scripts/stt_shadow_report.py`) | v PR |

## Running it

1. Zapnutie: na serveri `STT_SHADOW_ENABLED=true` + reštart, potom v appke `PUT /admin/app-switches` s `stt_shadow_enabled: true`. Vypnutie: stačí prepínač.
2. Z `apps/quiz-agent/` s `DATABASE_URL` a kľúčmi vyhodnocovača: `python scripts/stt_shadow_report.py --fill-verdicts --dry-run` (spočíta, nezapisuje), potom bez `--dry-run` (`--limit N`); vypíše počet LLM volaní. Opakovateľné.
3. Report: `python scripts/stt_shadow_report.py [--since 2026-12-10] [--json]` — len agregáty, nikdy texty; posledný riadok „Decision readiness".
4. Kredity: ElevenLabs Starter = 30 000 kreditov = 30 h Scribe (batch), teda ~1000 kreditov/h, ~0,28 kreditu/s. Predpoklad 1 kredit/s v `stt_shadow.py` je približne 3,6x konzervatívny; strop 1500 = ~300 odpovedí po 5 s podľa jeho účtovania (v skutočnosti ~420 kreditov).

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#258 — Tieňové porovnanie rozpoznávania odpovedí OpenAI a ElevenLabs v bete** (founder 2026-12-10) — beta odpovede idú na pozadí aj do ElevenLabs Scribe, dvojice sa ukladajú na vyhodnotenie; krok 1 v PR, vypnutý; čaká sa na súhlas foundera s 30-dňovým uchovaním textov — [plán](../issues/issue-258-stt-shadow-comparison.md)
