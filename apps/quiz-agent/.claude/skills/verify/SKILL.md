---
name: verify
description: Verify a quiz-agent (live quiz backend) or packages/shared change by starting the API on a throwaway database, playing a quiz over HTTP and calling the endpoints the change touched, plus the contract check the iOS app depends on.
---

# Verify quiz-agent

Works in the cloud and on the Mac. `scripts/backend-local.sh` starts Postgres, Redis and both APIs with a clean environment: throwaway database, placeholder keys, no `.env`. It refuses a checkout that has a `.env`; on the Mac use a git worktree (Docker via colima must run; the first call installs a `.venv` from `uv.lock`). In the cloud run `bash scripts/cloud-setup.sh` first if the environment was not set up.

## 1. Start and play

```bash
scripts/backend-local.sh up      # ~10 s; quiz-agent :18002, quiz-pack-api :18003
scripts/backend-local.sh play    # one whole quiz: right, wrong and skipped grading, score 2 of 3
```

`play` failing means the core quiz is broken: stop and fix that first.

## 2. Exercise what you changed

```bash
TOKEN=$(scripts/backend-local.sh token)
curl -si http://127.0.0.1:18002/api/v1/<endpoint> -H "Authorization: Bearer $TOKEN"
```

- Admin endpoints: `scripts/backend-local.sh admin http://127.0.0.1:18002/api/v1/admin/<endpoint>`.
- Need particular data: `scripts/backend-local.sh db -c "UPDATE …"`. Seed questions (6 en, 3 sk): `scripts/backend_local_seed.sql`.
- Call it the right way **and** one wrong way (no token, someone else's session, bad value). Read the response body, not only the status.
- Changed code after `up`: run `up` again, there is no reload.
- Logs: `tail -50 $(scripts/backend-local.sh logs | head -1)`. An unexpected ERROR or traceback fails the check. "difficulty_fallback" and "health alerts" are normal: the seed is tiny.

**What this cannot show:** no AI provider is reachable, so AI grading of free text, translation, transcription and speech end in their fallback. A change to those paths is NOT verified here: say so, and cover the parsing and the failure path with tests.

## 3. Contract with the app

```bash
scripts/backend-local.sh contract    # breaking changes against every live iOS build
```

If a request or response model changed, also run `/verify-api` (the Swift structs must match). A failure here breaks installed apps: expand, never edit the ignore file just to pass (`.claude/rules/shared.md`, API Contract).

## 4. Tests and clean-up

```bash
scripts/backend-local.sh test quiz-agent    # as CI: DB tests must run, not skip
scripts/backend-local.sh test shared        # when packages/shared changed
scripts/backend-local.sh down
```

A `packages/shared` change also needs `apps/quiz-pack-api/.claude/skills/verify/SKILL.md`.

## Verified means

`play` passed, the changed endpoint returned what the change promises (keep the request and the response), the wrong call was refused as intended, the log is clean, `contract` is all `ok`. Anything missing: **NOT VERIFIED**, with the reason, in the first line.
