---
name: testflight
description: Trigger TestFlight release build via GitHub Actions (fastlane + match). Builds IPA, uploads to TestFlight.
model: haiku
allowed-tools: Bash
argument-hint: "[release notes — optional]"
---

# TestFlight Release

Triggers the `ios-release.yml` GitHub Actions workflow which:
1. Runs on `xcode-27` (GitHub Xcode 27 image) with Xcode 27.0
2. Uses fastlane `match` (read-only) to import the distribution cert from `carquiz-certs` repo into an isolated keychain
3. Runs `fastlane ios beta` (staging) or `fastlane ios release` (production) — archives, exports IPA, uploads to TestFlight
4. Auto-increments the build number past the latest TestFlight build of BOTH apps (one counter, so `ios/<version>-b<build>` tags stay unique)
5. Uploads IPA + dSYM as workflow artifacts (14-day retention) for Sentry symbolication

## Two apps (#234 — Trubbo Beta)

| Build | App in ASC / TestFlight | Bundle ID | Home-screen name |
|---|---|---|---|
| TestFlight build (`store` off, the default) | **Trubbo Beta** | `com.missinghue.hangs.beta` | Trubbo Beta (orange BETA band on the icon) |
| App Store variant (`-f store=true`) | **Trubbo** | `com.missinghue.hangs` | Trubbo |

Both can sit on one phone. The live app's TestFlight holds only App Store builds, for the check before submission. The beta's groups (Founder, family+friends) get every build automatically. Fastlane derives bundle id, match profile and export map from `APP_STORE_VARIANT`; a beta build refuses to start while `Config.revenueCatPublicSDKKeyBeta` is the placeholder. Catalog/price changes go to both apps (`docs/setup/release-flow.md`).

## Two environments (#101 env separation, staging deprecated)

| `environment` input | Lane | Scheme/config | APIs | Home-screen name |
|---|---|---|---|---|
| `staging` | `beta` | `Hangs-Staging` / `Release-Staging` | none (the staging servers were deleted 2026-12-02) | live bundle id, never built |
| `production` (default) | `release` | `Hangs-Prod` / `Release-Prod` | prod | see the two apps above |

Default to **production** — founder decision 2026-07-30 (staging deprecated until App Store launch; its backend no longer exists, so a staging build cannot load anything). Don't propose staging builds (founder 2026-10-08).

**Purchases:** TestFlight always uses the StoreKit sandbox, and prod honours sandbox purchases (`RC_ALLOWED_ENVIRONMENT` = `PRODUCTION,SANDBOX`, `apps/quiz-agent/app/config.py`), so the money path is tested on the production build.

## Prerequisites (one-time, already done)

Full setup runbook is in `docs/setup/TESTFLIGHT_SETUP.md`. Seven GitHub secrets must exist: `ASC_API_KEY_ID`, `ASC_API_ISSUER_ID`, `ASC_API_KEY_CONTENT`, `MATCH_GIT_URL`, `MATCH_PASSWORD`, `MATCH_DEPLOY_KEY`, `KEYCHAIN_PASSWORD`. If the workflow fails with a `Missing required secrets` error, see the runbook.

## Usage

### 1. Pre-flight — make sure main is pushed

The workflow builds from `main` on the remote. If there are unpushed commits, the TestFlight build won't include them.

```bash
git status
git log origin/main..HEAD --oneline   # must be empty
```

`main` changes only through merged PRs (`.claude/rules/shared.md`); local commits that aren't on `origin/main` are not in the build — land them through a PR first.

### 2. Pre-flight — verify prod backend is healthy

A TestFlight build is useless if the prod API is down or the question DB is empty. Always check before triggering. The `/api/v1/admin/health` endpoint is unauthenticated and returns alerts:

```bash
# Public liveness — must return 200 with "healthy"
curl -fsS https://api.trubbo.app/api/v1/health | python3 -m json.tool

# DB / runway — must return level != "critical" and total_approved > 0
curl -fsS https://api.trubbo.app/api/v1/admin/health | python3 -m json.tool
```

Stop and tell the user **before triggering the workflow** if any of these are true:
- liveness endpoint non-200 or `status != "healthy"`
- admin-health `level == "critical"`
- admin-health `total_approved == 0` (CRITICAL: No questions in database)
- admin-health `runway_days < 7` (warn — questions will run out soon)

Questions live in Postgres + pgvector; an empty count means the question store, not the app — check the server logs (`ssh trubbo-prod`, then `docker compose logs --since 30m quiz-agent` in `~/trubbo/repo/infra/hetzner`) for the store's startup errors before triggering.

### 3. Pick the check level (founder, 2026-12-18)

The workflow checks the commit before it builds; the founder's main complaint is waiting for a build, so do not over-check. Every change already passed the whole check on its pull request. The check runs on our own Mac (`mba`).

| Build | Check | Flag | Wait before the build starts |
|---|---|---|---|
| TestFlight, small change (a fix, a text, one screen; typical for a build asked from the phone) | quick: unit tests only | `-f quick_check=true` | about 10–20 min |
| TestFlight, larger changes (a new feature, several merged changes, anything touching audio, purchases or the quiz flow) | whole | none | about 1 h |
| App Store (`-f store=true`) | whole, always; all green | none (the workflow ignores `quick_check` and `skip_checks`) | about 1 h |

The founder may say which level they want; otherwise decide yourself by the table and say in the reply which one ran. A bad TestFlight build can be replaced by the next one; an App Store build cannot.

**The Mac must stay on while the check runs.** Check the runner first:

```bash
gh api repos/michalkalis/quiz-agent/actions/runners -q '.runners[] | [.name, .status, .busy] | @tsv'
```

- `online`: go on. For a whole check, tell the founder in the reply that the Mac has to stay on for about an hour; if they said they are about to turn it off, use the offline route.
- `offline`, or the Mac is going off: `gh variable set IOS_CHECK_ON_GITHUB --body true`, trigger with `-f quick_check=true` (GitHub's runners are slow and unreliable; an App Store build still gets the whole check there), and `gh variable delete IOS_CHECK_ON_GITHUB` when the Mac is back. While the variable is set every pull request check runs on GitHub too.

### 4. Trigger the workflow

```bash
# Production build (prod APIs, sandbox purchases included):
gh workflow run ios-release.yml --ref main -f environment=production -f notes="<short release notes>"
```

**No GitHub machine:** the upload job can sit in the queue and be cancelled after 15 minutes ("The job was not acquired by Runner of type hosted"; three times in a row on 2026-12-28). Add `-f own_mac=true` to build on our Mac `mba` instead. It must stay awake for about half an hour, and one job at a time runs on it. When the same app code already passed its check in the cancelled run, `-f skip_checks=true` saves repeating it.

Add `-f quick_check=true` for the quick level (step 3). Notes are optional. Keep them short — they show up in workflow run metadata, not in TestFlight itself.

### 5. Watch the run

```bash
# Get the run ID of the most recent release
gh run list --workflow=ios-release.yml --limit 1 --json databaseId,status,conclusion,headBranch

# Stream logs live (blocks until done; the job can run up to its 45-min timeout)
gh run watch <run-id>

# Or poll status without blocking
gh run view <run-id> --json status,conclusion,jobs
```

**Timing:** build + upload can take up to the job's 45-minute timeout (`ios-release.yml`). TestFlight then needs another ~5–10 min before the build is installable (Apple-side processing).

### 6. Handle failures

If the run fails, get the logs:

```bash
gh run view <run-id> --log-failed
```

Common failure modes (see `TESTFLIGHT_SETUP.md` troubleshooting table):

| Symptom | Likely cause |
|---|---|
| `Missing required secrets` | A GH secret is missing — re-run the `gh secret set` commands |
| `Invalid JWT token` | ASC API key revoked or `ASC_API_KEY_CONTENT` missing BEGIN/END lines |
| `No code signing identity found` | `MATCH_DEPLOY_KEY` SSH key can't reach `carquiz-certs` repo |
| `Build already exists` | Shouldn't happen — Fastfile auto-bumps via `latest_testflight_build_number + 1` |
| Xcode version mismatch | Runner's Xcode changed — check `Select Xcode 27.0` step logs |

Do NOT amend the failing commit or force-push. Diagnose, fix forward, push a new commit, re-trigger.

## Export compliance

Info.plist has `ITSAppUsesNonExemptEncryption = false` baked in — the app declares it uses only exempt encryption (HTTPS/TLS and Apple's system crypto frameworks; no custom crypto). Uploaded builds arrive in TestFlight as **"Ready to Submit"**, skipping the Missing Compliance prompt.

If a build ever shows **"Missing Compliance"** (e.g. the Info.plist key got lost):

```bash
cd apps/ios-app/Hangs
PATH="/opt/homebrew/opt/ruby@3.3/bin:$PATH" bundle exec fastlane ios set_compliance bundle_id:com.missinghue.hangs.beta   # or com.missinghue.hangs
```

This uses Spaceship ConnectAPI to PATCH `usesNonExemptEncryption=false` on the latest build of that app. It's idempotent — no-op if already declared.

**Before running it, confirm the declaration is still accurate:** no custom crypto algorithms were added since last review (grep for `CommonCrypto`, `CryptoKit`, third-party crypto libs). If any custom encryption exists, the correct answer may be `true`, which requires a US government export compliance classification — stop and ask the user.

## Notes

- **Manual-only trigger.** No auto-release on push to main — releases are deliberate.
- **Concurrency group** `ios-release` prevents parallel runs (avoids match cert locks and build number races).
- **Keychain is isolated.** The workflow creates a temporary keychain and deletes it in `always()` cleanup — nothing leaks to the runner's login keychain.
- **Local builds still work.** After the one-time bootstrap, `bundle exec fastlane ios beta` works locally too, but prefer CI for consistency.
