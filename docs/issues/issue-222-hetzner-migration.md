# #222 — Presun backendu z Fly.io na Hetzner

**Triage:** chore · done
**Status:** 2026-12-25: presun hotový 2026-11-06, Fly úplne zrušené 2026-12-02 (PR #1069). Predošlé označenie: chore · ready-for-agent · Staršie: 2026-11-02 founder: presunúť na Hetzner, údržbu (zálohy, aktualizácie, dohľad) robí agent; server vytvára agent; Fly zrušiť po skončení App Store review. Founder má Hetzner účet.
**Súvisí:** #217 — verejné vydanie v App Store · [analýza nákladov](../research/hetzner-migration-cost-2026-11-02.md)

## Cieľ

Celý backend (quiz-agent, quiz-pack web + worker, Postgres/pgvector, Redis) beží na jednom Hetzner serveri (Docker Compose + Caddy). Hráč nespozná rozdiel okrem rýchlejšieho prvého načítania. Fly ostane len ako malý presmerovač pre staré buildy, potom zmizne úplne.

**Hotové =** prod na Hetzneri ≥ 7 dní bez incidentu, zálohy + skúšobná obnova zelené, Fly účet len presmerovač (alebo prázdny), účet Fly ≤ ~$3/mes.

## Časovanie (rozhodnuté agentom 2026-11-02)

- **Počas App Store review sa prod nedotýkame.** Recenzenti Apple hrajú proti `*.fly.dev`; žiadna odstávka ani zmena DB, kým review nezbehne. 222.1–222.5 prod nemenia, idú hneď.
- **Prepnutie (222.6) až po schválení 1.1**, v tichej hodine (ráno, najmenej hráčov podľa analytiky), nie v deň vydania.
- **Na deň vyúčtovania Fly netreba čakať:** Fly účtuje za skutočné využitie po sekundách (stroje) a hodinách (disky), bez záväzku, faktúra mesačne. Čo zmažeme, prestane stáť hneď.
- **Fly sa nedá zrušiť celé hneď po review:** build 1.1 v review má natvrdo `quiz-agent-api.fly.dev` / `quiz-pack-api.fly.dev`. Tie adresy musia odpovedať, kým hráči neprejdú na build s vlastnou doménou (222.5) a min-verzia v `/app-config` staré buildy nevypne.

## Stav

- 2026-11-02: **222.1 hotové** (CAX11 Arm, fsn1; CX23 nedostupný). **222.2 hotové** — skúšobný stack na kópii prod DB, smoke zelené, ochrana IP overená. **222.3 monitoring** hotové (PR #672). **222.4** zálohy zo servera (PR #680, backups repo PR #1), nasadzovanie z CI rozpracované. **222.5** DNS `api`/`pack.trubbo.app` s certifikátmi. Presmerovač na Fly pripravený (PR #681). Postup prepnutia: [hetzner-cutover.md](../setup/hetzner-cutover.md). Founder 2026-11-02: beta schválená, netreba čakať na review.
- 2026-11-03: **nezávislé review prepnutia** → opravy: zmrazenie = nasadenie presmerovača (zastavený Fly stroj sa sám prebudí), `db-copy.sh` (kontrola zapisovačov, jedna transakcia, počty všetkých tabuliek, oba smery), návrat CI bez migrácií, WAL do R2 na Hetzneri (`trubbo-prod`, overené lokálne vrátane obnovy k času T), týždenné dopĺňanie a mba worker cez Hetzner, presmerovač vyskúšaný na dočasnej Fly appke, ochrana servera proti zmazaniu zapnutá. Na serveri treba ešte nainštalovať (krok 0 postupu).
- 2026-11-03 večer: **krok 0 hotový na serveri** — skripty nainštalované, WAL do R2 beží (archived > 0, failed 0), prvá základná záloha cez `basebackup` prešla, Caddy s novým nastavením, smoke oboch domén OK, `FORWARDER_SECRET` na oboch Fly appkách zhodný so serverom (odtlačok). Ostáva: termín prepnutia (kroky 1–6).
- 2026-11-06: **PREPNUTÉ.** Prod beží na Hetzneri od 10:44 UTC (výpadok 10:40–10:44, za údržbou; nikto vtedy nehral). Kópia DB: 40 tabuliek zhodných. Overené: smoke 4 adries, hra 3 otázky cez obe adresy (testovacia identita zmazaná), testovacie notifikácie Apple (Production + Sandbox) doručené cez presmerovač, RevenueCat webhook overí kľúč, nákupy od zmrazenia: 0 chýbajúcich, Sentry check-in workera OK, prod-monitor zelený, záloha + PITR na Hetzneri. CI premenné nastavené hneď (nie po 2 h: inak by ručný deploy prepísal presmerovač a nočná záloha by brala zmrazenú Fly DB). Návrat cez **Back** možný do kroku 7. Ďalej: krok 7 po 7 tichých dňoch (~11-13).
- 2026-12-02: **krok 7 čiastočne** (founder schválil): zmazané Fly appky `quiz-pack-db`, `quiz-pack-redis`, `quiz-agent-api-staging`, `quiz-pack-api-staging` (~8 $/mes). Presmerovače na `*.fly.dev` po zmazaní overené (200). Ostáva: starý prefix `quiz-pack-db/` v R2, ASC + RevenueCat webhooky priamo na `*.trubbo.app`, potom zmazať oba presmerovače (~4 $/mes), keď `min_version` vyradí buildy pred 1.2.
- 2026-12-02 neskôr: **krok 7 hotový, Fly prázdne (0 appiek).** RevenueCat webhook → `api.trubbo.app`, preposielanie Apple notifikácií v RevenueCat → `pack.trubbo.app` (Apple posiela do RevenueCat), staging webhook vypnutý. Monitoring a web bez `*.fly.dev` (PR #1068). Buildy volajúce Fly (≤ 1.2 b83): posledná udalosť 2026-11-05, 3 hráči na 1.1 (80) → founder schválil zmazanie oboch presmerovačov. R2 `quiz-pack-db/`: ponechaná len posledná záloha (2026-12-01) ako poistka, `trubbo-prod/` bez zmeny.

## Kroky

| # | Krok | Dotýka sa produ? |
|---|---|---|
| 222.1 | **Server:** Hetzner API token od foundera do `.env` (`HCLOUD_TOKEN`), agent vytvorí CX23 (Nuremberg/Falkenstein, Ubuntu 24.04, kľúč `~/.ssh/trubbo_hetzner`); Hetzner firewall (22 len kľúč, 80/443), unattended-upgrades, fail2ban, Docker, Caddy. Ak CX23 nedostupný: iná lokalita → CX33 → plán B z analýzy | nie |
| 222.2 | **Stack + skúška:** Compose (agent, pack web, pack worker, `pgvector/pgvector:pg17`, Redis 8), obnova z poslednej šifrovanej zálohy, testovacia adresa mimo appky; smoke testy oboch API | nie |
| 222.3 | **Kód nezávislý od Fly (spätne kompatibilný):** reťaz dôvery pre IP klienta (nižšie), uvicorn proxy hlavičky, ops_watch/provider_costs bez Fly metrík, URL v monitoringu/skriptoch z konfigurácie; funguje na Fly aj Hetzneri | nasadenie bez zmeny správania |
| 222.4 | **Prevádzka:** nasadzovanie z CI (obrazy do GHCR + SSH `compose pull/up`, migrácie samostatný krok, smoke), nočná šifrovaná záloha priamo zo servera + WAL do R2 (vlastný obraz pgvector + barman-cloud, **nový prefix** v R2, aby sa nebil s Fly archívom počas 7 dní návratu; PITR overenie presmerovať naň), týždenná skúšobná obnova, `mem_limit` pre každú službu a Postgres chránený pred OOM killerom, upozornenie na disk/pamäť/výpadok; tunel pre mba worker cez SSH | nie |
| 222.5 | **Vlastná doména:** `api.trubbo.app` + `pack.trubbo.app` (DNS u GoDaddy, TTL vopred znížiť na 300 s; Caddy získa certifikát hneď po prepnutí DNS, krátka medzera v TLS je očakávaná) do `Prod.xcconfig` → ide s najbližším buildom po 1.1; zatiaľ ukazuje na Fly, po 222.6 na Hetzner | nie (len DNS) |
| 222.6 | **Prepnutie (po schválení 1.1):** údržbový režim zap → finálny dump/restore (~15–30 min) → Fly appky nahradí presmerovač (Caddy `reverse_proxy`, 256 MB — nie HTTP redirect, URLSession by z POST spravil GET) na Hetzner → doména na Hetzner → App Store Server Notifications URL v ASC → smoke → údržba vyp. Fly DB a Redis ostanú zastavené 7 dní ako návrat späť | **áno** |
| 222.7 | **Upratanie Fly:** po 7 dňoch zmazať DB, Redis, worker, staging (staging brána presunutá na Hetzner v 222.4); presmerovač zrušiť, keď min-verzia vypne buildy s fly.dev | áno (len mazanie) |

## IP klienta cez proxy (222.3, podmienka pre 222.6)

Limity (vytváranie identít, auth, miestnosti) idú podľa IP. Dnes `quiz_shared/net/util.py` verí `Fly-Client-IP` od kohokoľvek — za Caddy na verejnom internete by sa dala podvrhnúť.
- **Priama prevádzka (doména):** Caddy prepíše `Fly-Client-IP`/`X-Forwarded-For` na `{remote_host}`; čo pošle klient, zahodí.
- **Cez Fly presmerovač (build 1.1):** presmerovač pošle `Fly-Client-IP` od Fly + tajnú hlavičku (zdieľané tajomstvo v secrets); Caddy hlavičku IP od presmerovača ponechá **len** s platným tajomstvom, inak ju prepíše na `{remote_host}`. Bez toho by všetci hráči 1.1 zdieľali jeden limit.
- uvicorn `--forwarded-allow-ips` len adresa Caddy kontajnera.
- Testy: podvrhnutá hlavička bez tajomstva sa ignoruje; s tajomstvom sa použije.

## Návrat späť (222.6)

- Rozhodnutie go/no-go do ~2 h po prepnutí (smoke, Sentry, objednávky). Návrat v tom okne = presmerovač aj doména späť na Fly stroje, Fly DB naštartovať; celá DB sa skopíruje z Hetzneru späť na Fly rovnakou cestou ako pri prepnutí (aj všetky nové zápisy), potom `reconcile` nákupov s Apple.
- Po tom okne len opravy dopredu; Fly DB ostáva 7 dní len ako záloha. Neskôr len obnova zo zálohy.

## Riziká

- Platobné notifikácie od Apple počas prepnutia → Apple ich opakuje, plus `reconcile` po prepnutí.
- Jeden server = jeden bod zlyhania → záloha mimo servera + overená obnova; obnova = nový server + restore (hodiny).
- Hetzner obmedzuje nové servery (od 2026-06-26) → 222.1 overí hneď na začiatku.

## Založenie servera — potrebné od foundera

API token (raz): Hetzner Console → projekt → **Security** → **API tokens** → **Generate API token**, oprávnenie **Read & Write** → hodnotu vložiť do root `.env` ako `HCLOUD_TOKEN=...` (nie do chatu).

## TODO detail (migrované z TODO.md 2026-12-25)

> - [~] **#222 — Presun backendu na Hetzner** (founder 2026-11-02) — jeden Hetzner server namiesto Fly, údržbu robí agent; počas App Store review sa prod nemení, prepnutie po schválení 1.1, Fly ostane len ako presmerovač pre staré buildy; **11-06 prepnuté, prod na Hetzneri**, ostáva upratanie Fly po 7 dňoch — [plan](../issues/issue-222-hetzner-migration.md)
