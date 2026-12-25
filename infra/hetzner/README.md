# Hetzner server (#222 — moving the backend to Hetzner)

One VPS runs the whole backend with Docker Compose: Caddy (TLS + proxy), quiz-agent, quiz-pack-api web + worker, Postgres 17 + pgvector, Redis.
Plan: [`docs/issues/issue-222-hetzner-migration.md`](../../docs/issues/issue-222-hetzner-migration.md).

| | |
|---|---|
| Server | `trubbo-prod-1`, Hetzner CAX11 (Arm, 2 vCPU, 4 GB + 2 GB swap), Falkenstein `fsn1`, Ubuntu 24.04 |
| Access | `ssh trubbo-prod` (user `trubbo`, key `~/.ssh/trubbo_hetzner`; password and root login off) |
| Firewall | Hetzner firewall `trubbo-web`: 22, 80, 443, ICMP. Postgres/Redis bind to 127.0.0.1 only (use an SSH tunnel) |
| OS updates | unattended-upgrades, auto reboot 04:30 UTC when needed; fail2ban on SSH |
| Hetzner API | `HCLOUD_TOKEN` in root `.env` (founder-created) → `hcloud server list`. Delete + rebuild protection on (2026-11-03) |
| Backups | nightly encrypted dump (backups repo `backup.yml`) + WAL to R2 every ≤ 5 min with a nightly base backup, 7-day point-in-time window ([`postgres/`](postgres/), [db-backup.md](../../docs/setup/db-backup.md)) |

## Layout on the server

- `~/trubbo/repo`: git checkout; the stack runs from `infra/hetzner/`.
- `infra/hetzner/env/*.env` (mode 600, server only, never in git):
  - `postgres.env`, `redis.env`: passwords, generated once on the server.
  - `quiz-agent.env`, `quiz-pack-api.env`: all app settings and secrets, including the alert e-mail settings (`ALERT_EMAIL_TO`, `ALERT_SMTP_PASSWORD`). Edit them on the server, then `docker compose up -d --force-recreate <service>`.
  - `wal.env`: R2 access for the WAL archive (barman server name `trubbo-prod`).
  - `caddy.env`: `AGENT_HOSTS`, `PACK_HOSTS`, `FORWARDER_SECRET`.
- Caddy refuses to start when `FORWARDER_SECRET` is empty (fails closed).

## Common tasks

| Task | Command (on the server, in `~/trubbo/repo/infra/hetzner`) |
|---|---|
| Status / memory | `docker compose ps` · `docker stats --no-stream` |
| Logs | `docker compose logs -f --since 10m quiz-agent` |
| Update code | `git fetch origin main && git checkout --detach origin/main && docker compose build quiz-agent pack-web && docker compose up -d` (deploys leave the checkout detached) |
| Migrations | `docker compose run --rm quiz-agent alembic upgrade head` (and `pack-web`) |
| Start the order worker | `docker compose --profile worker up -d pack-worker` (prod only: a copied DB would re-run real orders on paid keys) |
| psql | `docker compose exec postgres psql -U postgres -d quiz_pack` |
| Reload Caddy | `docker compose up -d --force-recreate caddy` (a checkout replaces the Caddyfile and the running container keeps seeing the old one, so `caddy reload` is not enough) |
| WAL archive status | `docker compose exec postgres psql -U postgres -c 'select * from pg_stat_archiver'` |
| Base backup now | `SSH_ORIGINAL_COMMAND=basebackup ~/trubbo/bin/backup-ssh.sh` |
| Social posts on time | cron `5 * * * * ~/trubbo/bin/social-publish-trigger.sh` starts the social-publish workflow hourly (GitHub's own schedule lags hours); token in `env/github-dispatch.env` |
| Prod tunnel for mba tools (on the Mac) | `infra/hetzner/local-prod-env.sh` writes the tunnel URLs with the server's passwords to the root `.env`; `session_worker_local.sh` opens the tunnel |

## Client IP

The apps rate-limit per the `Fly-Client-IP` header; the name is historical, Caddy sets it. Caddy overwrites whatever the client sends with the real peer address, so it cannot be spoofed.
The one exception, a request with `X-Trubbo-Forwarder: $FORWARDER_SECRET`, served the old `*.fly.dev` forwarder. Nothing sends it since 2026-12-02; the rule in the `Caddyfile` and the secret can go in a later change (Caddy refuses to start without the secret until then).

## Images

Both apps build from their `Dockerfile` with the repo root as context.

- Dependencies come from `uv.lock` (`uv export --locked --package <app>`, hashes verified), and CI installs the same lock. After changing a dependency in `pyproject.toml` run `uv lock` and commit `uv.lock`; an out-of-date lock fails CI and the image build.
- quiz-pack-api's script-only dependencies (gradio, geopandas, cartopy, matplotlib, deepl) live in its `scripts` extra, which the image leaves out.
- The apps run as the unprivileged user `app` (uid 10001). quiz-agent's `docker-entrypoint.sh` starts as root only to hand `/data` to it, then drops privileges.
- quiz-agent keeps no state on disk: sessions, ratings, translations and alert state are in Postgres, TTS audio in the private R2 bucket `trubbo-tts-cache` (the local `./data/tts_cache` is only a cache). Any new store goes to Postgres or R2, never to the container's disk.

## Deploy

`backend-deploy.yml` deploys to this server over SSH. After the tests it runs `ssh hetzner deploy <sha> <quiz-agent,pack>`; the deploy key is locked to [`deploy-ssh.sh`](deploy-ssh.sh) (forced command, `restrict`). The script takes a lock, refuses a sha that is not on `origin/main`, builds the touched images, runs `alembic upgrade head` before the swap, restarts the services (the worker only if it already runs), waits up to 120 s for health, and on failure rebuilds the previous sha without migrating (expand-only migrations; the older alembic would reject the newer revision) and exits non-zero. Containers stop with a 30 s grace period and Caddy holds requests (bodies up to 1 MB) for up to 30 s while one restarts, so a deploy is a pause, not a burst of errors. `ssh hetzner status` prints the live sha and `docker compose ps`. `ssh hetzner topup <langs> <count> <max_usd> <dry|write|cron>` runs the weekly fresh-question top-up (`fresh-topup.yml`) in a one-off 1 GB container, capped at $15. CI then smoke-tests `api.trubbo.app` and `pack.trubbo.app`.

Founder-set items (agents never create these):

1. Generate a deploy key pair; put the public key on the server in `~trubbo/.ssh/authorized_keys` as one line: `command="/home/trubbo/trubbo/bin/deploy-ssh.sh",restrict ssh-ed25519 AAAA... trubbo-ci-deploy`.
2. GitHub secret `HETZNER_DEPLOY_SSH_KEY` = the private key.
3. GitHub variable `HETZNER_KNOWN_HOSTS` = output of `ssh-keyscan -t ed25519 2.31.163.95`.

## Rehearsal state (2026-11-02)

- Prod DB copy restored (3 507 questions, alembic heads match prod).
- Worker not started; mails and background checks off (`ENVIRONMENT=staging`).
- Test URLs (not used by the app): `agent.2-31-163-95.sslip.io`, `pack.2-31-163-95.sslip.io`. Both pass `infra/deploy/smoke.sh`.

**Forced-command scripts live outside the checkout** (`~/trubbo/bin/`), because a deploy checks out another commit and must not rewrite the script that is running it. After a change to `deploy-ssh.sh` or `backup-ssh.sh` lands, install it by hand: `install -m 755 infra/hetzner/{deploy,backup}-ssh.sh ~/trubbo/bin/`.
Verified 2026-11-02: a real deploy of `main` through the CI key took 28 s, and bad input was rejected.
