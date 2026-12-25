# Fly.io Deployment Runbook — quiz-agent

> **Archived.** Every Fly.io app was shut down on 2026-12-02; production runs on Hetzner ([`infra/hetzner/README.md`](../../../infra/hetzner/README.md)). The files and commands below no longer exist.

> **Since 2026-11-06 production runs on Hetzner** (#222 — moving the backend to Hetzner; deploy and rollback: `/deploy` skill, [`infra/hetzner/README.md`](../../../infra/hetzner/README.md)). The Fly app `quiz-agent-api` now runs only the forwarder for `*.fly.dev`. **Do not run `fly deploy` from `apps/quiz-agent`**: it replaces the forwarder with the old app on the old Fly database. The image notes below still apply, because Hetzner builds the same Dockerfiles.

- **Production URL (until 2026-11-06):** https://quiz-agent-api.fly.dev (Fly.io, 1 machine, no volume, bluegreen deploys)

## Pitfall 1 (RETIRED 2026-10-16): Dockerfile pip deps drift from pyproject.toml

Both Dockerfiles used to install a hand-copied `pip install ...` list, and a
dep added only to `pyproject.toml` crash-looped prod (`slowapi`, `sentry-sdk`,
`pydub`, `httpx` all drifted). Since #207 task 207.24 the images install from
`uv.lock` (`uv export --locked --package <app>` + hashes) and CI installs the
same lock, so what CI tests is what ships. What remains:

- Change a dependency in `pyproject.toml` → run `uv lock` and commit
  `uv.lock`; an out-of-date lock fails CI and the image build (`--locked`).
- quiz-pack-api script-only deps (gradio, geopandas, cartopy, matplotlib,
  deepl) live in its `scripts` extra, which the image leaves out.
- The app runs as the unprivileged `app` user (uid 10001). quiz-agent's
  `docker-entrypoint.sh` chowns the root-owned `/data` volume at boot, then
  drops privileges; `fly ssh console` still opens a root shell.

## Pitfall 2 (RETIRED 2026-07-07): CHROMA_PATH / mount mismatch

ChromaDB was decommissioned in #41 (Phase B done 2026-07-07): `/data/chroma`
wiped, `CHROMA_PATH` secret unset, code reads only Postgres/pgvector via
`DATABASE_URL`. Questions live in pgvector; final Chroma backup:
`docs/archive/scripts-chroma/chroma_prod_full_backup_2026-07-07.json`.

**No volume since step 6 of task 207.20 (resilience design, #207 — production readiness), 2026-10-16.** quiz-agent keeps no state on
its machine: sessions, ratings, translations and alert state are in Postgres,
TTS audio in the private R2 bucket `trubbo-tts-cache` (the local
`./data/tts_cache` is a per-machine L1 only). That is what lets one machine
deploy `bluegreen` with no request loss. Any new on-disk store must go to
Postgres or R2, never the machine disk. The old prod volume
`vol_v3gn898ylew5geo4` was destroyed 2026-10-19 after checking that every
TTS clip (654) is in R2 and every translation (66) in Postgres; rollback to a
volume is no longer possible.

Historical note: the CHROMA_PATH/mount mismatch bit twice (2026-04-21,
2026-05-03 — empty DB ~17h). If a `[[mounts]]` change ever breaks the
remaining `/data` consumers, `/api/v1/admin/health` + the `testflight`
pre-flight are the detection points.
