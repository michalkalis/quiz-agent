# Runbook výpadku (#207 — pripravenosť na produkciu, úloha 207.27)

Jedna stránka na prvých 15 minút výpadku. Podrobnosti sú v odkazovaných návodoch, tu sa neopakujú.

**Kto čo robí:** agent (session na laptope alebo `mba`) diagnostikuje, prepína prepínače, robí rollback a obnovu DB sám (prod operácie sú povolené natrvalo). Prod beží od 2026-11-06 na Hetzner serveri `trubbo-prod` ([infra/hetzner/README.md](../../infra/hetzner/README.md)). Founder rozhoduje len o tom, čo ide navonok (text oznamu nad rámec šablóny nižšie, refundy, odpovede zákazníkom) a robí kroky, ku ktorým agent nemá prístup (App Store Connect, Apple refund, podpisy).

## 1. Ako sa o výpadku dozvieme

| Zdroj | Čo chodí | Oneskorenie |
|---|---|---|
| E-mail `[Trubbo ALERT] <kľúč>: <stav>` od `monitor@trubbo.app` | Len keď to hráči cítia teraz alebo čoskoro: quiz-agent neodpovedá (3 min), pack worker mŕtvy 30 min, disk / pamäť / DB spojenia produkčných appiek ≥ 70 % (pamäť 90 %), p95 odozvy > 8 s 15 min v kuse pri ≥ 30 požiadavkách / 10 min, kredity providerov, zlyhaná kontrola kreditov, denný rozpočet ElevenLabs, zaplatené objednávky visia alebo sú na refund. Zálohy (WAL archív, PITR) sa len logujú, vidno ich v `GET /api/v1/admin/ops-health` | 3 až 30 min |
| E-mail `[Trubbo OK] <kľúč> recovered` | ten istý problém sa vyriešil (1 mail na problém, deploy nespamuje) | — |
| GitHub e-mail o zlyhanom behu `prod-monitor` | zdravie oboch API, visiace objednávky, heartbeat workera, aj keď **padol celý server** (vtedy nemá kto poslať `[Trubbo ALERT]`) | ~30 min až 4 h |
| GitHub issue `deploy-failed` (e-mail) | `backend-deploy.yml` zlyhal (testy alebo nasadenie) | hneď |
| Sentry (org `missinghue`, projekt `carquiz`) | pády appky, chyby a varovania backendu (Sentry Logs 30 dní) | bonus, nie alarm |
| Sentry e-mail „Production problem“ | nový alebo vrátený problém backendu, výpadok (uptime koreňa quiz-agent-api každú minútu, cron monitory) alebo skok chýb > 25 za 5 min; pády iOS nie | ~3 min |
| Issue v súkromnom `trubbo-triage` (#218 — pády a spätná väzba automaticky) | nový problém zo Sentry, hlásenie z TestFlightu a spätná väzba z appky, s rozborom od Claude. Opravu spustí founder štítkom `oprav` (alebo komentárom `/oprav`), výsledok je PR v `quiz-agent`. Lavína hlásení: prepínač `triage_bridge_enabled` na `false` ([app-switches](app-switches.md)) | do 15 min |

Mechanika alarmov: `packages/shared/quiz_shared/ops_alerts.py`, `.github/workflows/prod-monitor.yml`. Gmail filter na `[Trubbo ALERT]` = dôležité (founder krok v #207).

## 2. Prvé kontroly (5 min)

1. Zdravie: `curl -s https://api.trubbo.app/api/v1/health` a `curl -s https://pack.trubbo.app/health`.
2. Celkový stav jedným volaním (disk, pamäť, DB, odozva, worker ping): `curl -s -H "X-Admin-Key: $KEY" https://api.trubbo.app/api/v1/admin/ops-health`; kredity: `.../api/v1/admin/provider-balances`.
3. Kontajnery a logy: `ssh trubbo-prod`, v `~/trubbo/repo/infra/hetzner` `docker compose ps`, `docker stats --no-stream`, `docker compose logs --since 10m <služba>` pre `quiz-agent`, `pack-web`, `pack-worker`, `postgres`, `redis`. Worker musí bežať.
4. Čo sa zmenilo: posledný beh `gh run list -w backend-deploy.yml -L 3`, na serveri nasadený kód `git -C ~/trubbo/repo rev-parse HEAD`. Výpadok krátko po deployi = najprv rollback (bod 4), potom hľadať príčinu.
5. Hetzner: https://status.hetzner.com (Falkenstein `fsn1`); providery: status stránky Anthropic, OpenAI, ElevenLabs, OpenRouter.
6. Objednávky, ktoré čakajú alebo sú na refund: `curl -s -H "X-Admin-Key: $PACK_KEY" https://pack.trubbo.app/api/v1/admin/orders/attention`.

Admin kľúče: GitHub secrets `QUIZ_AGENT_ADMIN_API_KEY` (`$KEY`) a `QUIZ_PACK_ADMIN_API_KEY` (`$PACK_KEY`), na laptope v `.env`.

## 3. Prepínače (bez reštartu, hneď)

Všetko cez `PUT /api/v1/admin/app-switches`, príkazy a hodnoty v [app-switches.md](app-switches.md):

- **Oznam** (`notice_sk` / `notice_cs` / `notice_en`): pri každom výpadku, ktorý používateľ cíti dlhšie ako ~10 min.
- **Objednávky stop** (`orders_enabled: false`): keď nebeží generovanie balíčkov, DB alebo platby. Existujúce objednávky bežia ďalej.
- **Minimálna verzia** (`min_version_app_store` / `min_version_testflight`): keď je chyba v konkrétnom builde a oprava je už v App Store / TestFlight.
- **Odporúčaná verzia** (`recommended_version_*`, #214 — odporúčaná aktualizácia a údržba): nová verzia je vonku a chceme hráčov jemne posunúť, bez blokovania.
- **Údržba** (`maintenance_enabled` + `maintenance_*`): kvíz by aj tak zlyhal (migrácia, výpadok providera, rozbité otázky); spolu s oznamom pre staršie buildy.
- Automatické poistky, ktoré netreba prepínať: záložný hlas pri dennom strope ElevenLabs, záložný hodnotiteľ odpovedí na priamom OpenAI, prepnutie embeddingov z OpenRouter na OpenAI pri kritickom kredite (príde v maile).
- Celé AI na kanonických providerov: `LLM_GATEWAY=direct` v `env/quiz-agent.env` a `env/quiz-pack-api.env` na serveri, potom `docker compose up -d --force-recreate quiz-agent pack-web` (+ `--profile worker … pack-worker`, ak beží); reštartuje kontajnery, preto až keď prepínače nestačia. Pozri `.claude/rules/backend.md`.

## 4. Rollback backendu

Normálna cesta je nasadiť opravu cez `gh workflow run backend-deploy.yml --ref main -f apps=<app>`. Zlyhaný krok „Deploy to Hetzner“ sa vracia sám (`deploy-ssh.sh`, bez migrácie; v logu `rolled back to …`). Keď je zlý kód už živý a treba späť hneď: `/deploy` skill, sekcia Rollback (`.claude/skills/deploy/SKILL.md`), na serveri checkout posledného dobrého sha (tag `deployed/<app>`), `docker compose build` a `up -d` bez migrácie (migrácie sú len pridávajúce, DB sa nikdy nevracia `alembic downgrade`). Potom smoke: `infra/deploy/smoke.sh <app> https://api.trubbo.app` (quiz-agent) alebo `https://pack.trubbo.app` (quiz-pack-api).

Ručný deploy aj CI berú ten istý zámok na serveri, `/tmp` zámok netreba.

## 5. Obnova databázy

Dáta poškodené / zmazané alebo zmizol DB stroj: [db-backup.md](db-backup.md), časť Obnova. **Pozor:** overený postup obnovy do prod DB na Hetzneri zatiaľ nie je napísaný; funguje obnova k času T z R2 (db-backup.md, barman server `trubbo-prod`) do samostatného kontajnera. Najprv **Objednávky stop** (bod 3) a oznam, potom obnova do novej DB vedľa pôvodnej, prepnutie až po kontrole, a **vždy** `python -m app.storekit.reconcile` (db-backup.md, časť Obnova): porovná App Store nákupy s DB a dorobí objednávky zaplatené po čase zálohy; čo sa dorobiť nedá, ide na refund. Na konci prepínače späť (`reset`). Staré dáta (`quiz_pack_broken`) mazať až po reconcile.

### 5a. Výpadok celého servera

Prod je jeden Hetzner server; postup pre jeho úplný výpadok zatiaľ nie je napísaný. Vtedy nemá kto poslať `[Trubbo ALERT]` a nefungujú ani prepínače (sú v DB): signál je len zlyhaný `prod-monitor` a https://status.hetzner.com. Čo platí:

- **Token na R2 archív je mimo servera:** čítací token v root `.env` na laptope (`PITR_R2_ACCESS_KEY_ID`, `PITR_R2_SECRET_ACCESS_KEY`, `PITR_R2_ENDPOINT`, `PITR_R2_BUCKET`), ďalší v GitHub secrets súkromného repa (len pre workflow).
- **Namerané 2026-10-19 (ešte na starom hostingu):** strata dát ~1,5 min (zaručené ≤ 5 min), obnova databázy ~11 min. Celý vtedajší postup: [archív](../archive/fly/db-restore-fly.md).

## 6. Pack worker nebeží

- Worker (`pack-worker` na serveri) padol: alarm `pack worker: down`. Na serveri v `~/trubbo/repo/infra/hetzner`: `docker compose ps pack-worker` a `docker compose logs --since 30m pack-worker`; logy ukážu dôvod (Redis, kredit Anthropic, OOM). Štart: `docker compose --profile worker up -d pack-worker`.
- Worker sa po páde reštartuje sám (`restart: unless-stopped` v `compose.yml`) a pri štarte čaká na Redis až ~10 min (#207 úloha 207.29 — incident: pack worker stál). Ak napriek tomu stojí, bol zastavený ručne (`docker compose stop`); vtedy ho spusti ručne.
- Záloha na `mba` preberá **len beta (Sandbox) objednávky** sama po 5 min bez heartbeatu, nič sa neprepína. Objednávky z App Store čakajú vo fronte na hlavný worker. Postup a núdzové prepnutie: [session-worker-mba.md](session-worker-mba.md).
- Výpadok dlhší ako ~1 h: **Objednávky stop** + oznam; visiace zaplatené objednávky z `orders/attention` po oprave dobehnú samy (sweep), inak refund cez Apple.

## 7. Komunikácia s používateľmi

- **V appke:** oznam (bod 3), krátko, bez technických detailov, všetky tri jazyky naraz. Šablóna: sk „Niektoré funkcie dnes nefungujú, opravujeme to.“ · cs „Některé funkce dnes nefungují, opravujeme to.“ · en „Some features aren't working right now. We're fixing it.“ Po vyriešení oznam `reset`.
- **Zákazník s problémom objednávky:** odpoveď z `hi@trubbo.app`; refund robí Apple (zákazník cez reportaproblem.apple.com), my objednávku dorobíme alebo potvrdíme refund. Text odpovede schvaľuje founder.
- **TestFlight testeri:** pri chybe buildu poznámka v „What to Test“ ďalšieho buildu, buildy len na žiadosť foundera.
- **Web:** stránka podpory `apps/website/public/*/support.html` len pri dlhom výpadku (viac ako deň).

## 8. Po incidente

Do 24 h krátky záznam do issue (`docs/issues/`): čo sa stalo, kedy alarm prišiel vs. kedy problém začal, čo pomohlo, čo zmeniť, aby to alarm chytil skôr alebo to nenastalo. Prepínače a zámky vrátiť, oznam zrušiť.
