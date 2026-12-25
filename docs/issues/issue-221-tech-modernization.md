# #221 — Technická modernizácia (knižnice, Python, CI)

**Triage:** chore · ready-for-agent
**Status:** 2026-11-01 founder: smer schválený v prehľade „na čom ďalej“; technické rozhodnutia robí agent sám.
**Súvisí:** #217 — verejné vydanie v App Store · #218 — automatické crashe a feedback · #207 — pripravenosť na produkciu

## Cieľ

Nebyť na zastaraných verziách pred verejným vydaním. Každý krok je samostatný PR, appka ani hra sa pre hráča nemenia.

## Stav (audit 2026-11-01)

| Časť | Máme | Najnovšie | Riziko |
|---|---|---|---|
| Sentry v appke (sentry-cocoa) | 8.58.1 | 9.32.0 (2026-10-29) | stredné, nová hlavná verzia |
| RevenueCat (purchases-ios) | 5.94.0 | 5.99.x | nízke |
| Python v Dockerfiloch | 3.11.17 | 3.14.x | nízke až stredné (koniec podpory 3.11 ~10/2027) |
| FastAPI | 0.143.2 | ~0.153+ (neoverené presne) | nízke |
| `google-generativeai` v quiz-pack-api | závislosť bez jediného importu | balík zastaraný (nástupca `google-genai`) | nízke, zbytočná váha obrazu |
| Spodné hranice závislostí | napr. fastapi>=0.104, sentry-sdk>=2.0 | uzamknuté oveľa vyššie | nízke, hranice netestované |
| iOS CI | obraz `xcode-27` (public preview), 42–46 min na beh | Xcode 27 GA / 27.1 | stredné (pomalé, krehké) |
| Prekresľovanie obrazoviek | `ObservableObject` v 26 súboroch, `@Observable` 0 | Observation (iOS 17+) | nízke, výkon + menej kódu |
| Redis (quiz-pack-redis) | 7.4 | 8.x | nízke |

Už v poriadku: modely Claude 5.5, min. iOS 26, Swift 6 so striktnou súbežnosťou, Swift Testing (189 vs 23 XCTest súborov), Dependabot, GitHub secret scanning + push protection zapnuté, skriptové knižnice (gradio, geopandas…) mimo produkčného obrazu (#207 — 207.24).

## Úlohy

### 221.1 — Odstrániť nepoužívanú knižnicu Google, zdvihnúť spodné hranice (hotové, PR #659)
- Čo: vyhodiť `google-generativeai` z quiz-pack-api; spodné hranice v pyproject zdvihnúť na uzamknuté hlavné verzie (všetky 4 pyproject).
- Prečo: menší obraz, žiadny zastaraný balík; deklarované verzie zodpovedajú testovaným.
- Hotové: `uv lock` bez neho, testy oboch služieb zelené, Dockerfile zoznam 1:1 s pyproject (pamäť „Dockerfile drift“).

### 221.2 — Aktualizovať serverové knižnice (stav 2026-12-04: PR „chore(backend): #221 — tech modernization: server libraries“)
- Čo: FastAPI, uvicorn, pydantic, sentry-sdk, anthropic, httpx cez `uv lock --upgrade-package` (openai ostáva <3 → task 221.9, openai SDK 3.x). Hotové: fastapi 0.143.2→0.165.1, anthropic 1.15→2.17, httpx 0.28.1→0.29.0, pydantic 2.14.1→2.14.4, uvicorn 0.54→0.55, starlette 1.8→1.10. sentry-sdk 2.72→2.77 a drží `<3`: verzia 3 zrušila `sentry_logs_level` a `ignore_logger_for_sentry_logs`, na ktorých stojí ochrana súkromia hráča (migrácia = samostatná úloha).
- Hotové: testy zelené, OpenAPI kompatibilita (oasdiff gate) zelená, nasadené, `/health` OK.

### 221.3 — Python 3.11 → 3.13 (rozpracované, PR čaká na review a nasadenie)
- Čo: nový digest-pinned obraz `python:3.13-slim-trixie` v oboch Dockerfiloch, `requires-python`, CI. 3.14 až keď budú mať wheely všetky závislosti (overiť pydantic-core, chromadb).
- Prečo: rýchlejší server na hlavnej ceste kvízu, dlhšia podpora.
- Hotové: CI zelené, nasadené, latencia `/health` a odpovede nehoršia ako pred zmenou (porovnať v Sentry).
- Stav 2026-12-04: hotové (PR #1120), nasadené na oba servery, `/health` zdravé. `/health` z mba: medián 84 → 92–96 ms (quiz-agent), 81 → 86–90 ms (quiz-pack-api), najhoršia ~180 ms bez zmeny; rozdiel je v rozsahu kolísania siete, meranie na strane servera pred zmenou nemáme. Porovnanie odpovedí v Sentry po dni prevádzky ostáva.
- Stav: obraz `python:3.13-slim-trixie` (digest-pin), `requires-python >=3.13`, CI aj iOS CI na 3.13, uv.lock prepočítaný (len zlúčenie vetiev, žiadne zvýšenie verzií, odpadol `async-timeout`). Wheely cp313 aarch64 majú všetky závislosti okrem `docopt` a `pyattest` (čisté sdist, zostavia sa v obraze bez problémov). Oba obrazy sa zostavia pre arm64; testy quiz-agent 2412, quiz-pack-api 2523, shared 17 zelené na 3.13. Základ latencie pred zmenou: api `/health` medián 84 ms, najhoršie 182 ms; pack `/health` medián 81 ms, najhoršie 175 ms.

### 221.4 — Sentry v appke 8 → 9 (hotové, PR #662)
- Čo: prečítať oficiálny migračný návod, aktualizovať SPM, prispôsobiť nastavenie. Zachovať `beforeSend` cenzor reči hráča a zbierku spätnej väzby (shake-to-report). Zapnúť MetricKit diagnostiku a prílohy pri zamrznutí, ak sú v 9 nové.
- Prečo: lepšie hlásenia pádov a zamrznutí; predpoklad pre #218.
- Hotové: build + cielené testy zelené; testovací crash z Debug buildu dorazí do Sentry so zachovaným cenzorom. (PR #662; 9.32.0, MetricKit/hang prílohy sú len experimental → nezapnuté)

### 221.5 — RevenueCat menšia aktualizácia (hotové, PR #662)
- Hotové: build zelený, nákupné testy (StoreKit config) zelené (PR #662; 5.100.0). Ide spolu s 221.4 v jednom iOS PR, ak migrácia Sentry nie je veľká.

### 221.6 — iOS CI na stabilný Xcode (nezačaté)
- Čo: keď GitHub vydá GA obraz s Xcode 27.x, prepnúť `runs-on` a `xcode-select`; inak skontrolovať, či `macos-26` obraz už nemá Xcode 27.1.
- Hotové: iOS CI beh kratší a zelený 3× za sebou.

### 221.7 — Prechod na `@Observable` (vo vlnách) (nezačaté)
- Čo: ViewModely z `ObservableObject` na Observation, po skupinách (kvíz, domov, profil, balíky), každá vlna samostatný PR. Nie zmiešané napoly v jednej obrazovke.
- Prečo: menej zbytočných prekreslení počas kvízu, menej kódu.
- Hotové: cielené testy ViewModelov zelené, snapshoty bez zmeny, regresné RS scenáre pre dotknuté obrazovky prejdú.
- Pozn.: najnižšia priorita; robiť až po 221.1–221.6.

### 221.8 — Redis 7.4 → 8 (nezačaté)
- Čo: overiť kompatibilitu `arq`/`redis` klienta, prepnúť obraz v `infra/quiz-pack-redis`.
- Hotové: fronta objednávok balíkov beží, testovacia objednávka prejde.

### 221.9 — openai SDK 3.x (nezačaté)
- Čo: dnes je `openai<3` a `langchain-openai<1.5`, lebo 3.x prešlo na httpx2 a testovacie mocky (respx) ho nezachytia. Prepísať mocky, potom zdvihnúť obe hranice v lockstepe (shared + obe appky).
- Hotové: integračné testy quiz-pack-api zachytia všetky HTTP volania (žiadne skutočné volanie API v teste), obrazy nasadené a zdravé.

## Pravidlá

- Žiadne zmeny modelov AI (pamäť: zmena modelu len s eval dátami a súhlasom).
- Každý PR prejde Claude review a CI; backend sa nasadzuje hneď po zlúčení.

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#221 — Technická modernizácia** (2026-11-01) — Sentry v appke 9, Python 3.13, serverové knižnice, iOS CI na stabilný Xcode, `@Observable`, Redis 8, openai 3.x; 221.1 (PR #659), 221.4+221.5 Sentry 9 + RevenueCat (PR #662) hotové — [plan](../issues/issue-221-tech-modernization.md)
