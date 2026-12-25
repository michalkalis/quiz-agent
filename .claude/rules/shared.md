# Shared Development Standards

## Git Workflow

**PR workflow with independent review (founder, 2026-08-26).** Every change lands on `main` through a pull request — no direct pushes (soft lock: repo ruleset with admin bypass reserved for emergencies only; using the bypass requires an explicit founder heads-up).

Flow per change/feature:
1. Branch from `main`: `<type>/<slug>` (e.g. `feat/166-fact-check`, `fix/timer-crash`). Commits on the branch follow Conventional Commits.
2. Push the branch and open a PR (`gh pr create`) with a conventional title and a short body (what + why, issue ref).
3. Wait for the independent review: the **Claude Code Review** GitHub Action (fresh cloud context, no session bias) posts inline findings on every PR, plus path-filtered CI.
4. Address review findings: fix or explicitly rebut each one in the PR thread. Pushing fixes re-triggers the review.
5. Merge autonomously (**squash**, PR title becomes the commit subject) once the review is clean/addressed and CI is green. Product-level findings (UX, scope, monetization) go to the founder before merge; technical findings the agent resolves itself.

Granularity: one PR per coherent change. Don't batch unrelated work into one PR; don't split one logical change across PRs. Docs-only/memory-only housekeeping follows the same flow (review is cheap on tiny diffs).

Destructive ops (force-push, reset --hard, amend, history rewrites) require a heads-up. Force-push to your own un-merged PR branch after a rebase is fine.

### Releases: trunk-based, tagged builds (founder, 2026-10-16)

`main` is production: the redesign (1.1+) ships from it. Which build variant goes to which tester group / App Review, environments and versioning: `docs/setup/release-flow.md`. Agents work on short-lived branches merged through PRs; unfinished features stay behind flags (server `/app-config` or build-config flags like CarPlay's `Local.xcconfig`), never on long-lived branches.

- **Every uploaded build is tagged** `ios/<version>-b<build>` by `ios-release.yml` (`-staging` suffix for the staging lane). Store versions are found by tag, not by branch.
- **Hotfix for a live store version** only when `main` already carries unreleased work that must not ship; otherwise fix on `main` and ship the next build. Procedure: `docs/setup/release-flow.md` (Git).
- **Strict checks sit on the road to the App Store, not on every change (founder, 2026-12-25).** Pull requests and beta (TestFlight) builds stay light; an App Store build needs the full set of checks green for its exact commit (the "Release gate" job in `ios-release.yml`, rule in `infra/ci/release_gate.py`; `docs/setup/release-flow.md`). Do not add required checks to pull requests to make things "safer".
- **Backend** deploys from `main` only and must keep every live app version working (store version + any TestFlight build still in testers' hands): no breaking API changes; the min-version switch in `/app-config` retires old builds.

### Commit Messages
Follow Conventional Commits: `<type>(<scope>): <subject>`

**Types:** feat, fix, docs, style, refactor, test, chore
**Scopes:** ios, backend, questions, web, shared, ci

## Referring to Issues & Tasks

A number is an identifier, never a label. Never write a bare `#45` or `42.20` in prose, commits, or docs — always pair it with its short human title so it reads on its own:

- ✅ `#45 — iOS MCQ voice + redesign`, `task 42.20 (make MCQ patterns selectable)`
- ❌ `reclassified #45`, `42.20 unblocked`

The number stays as the stable anchor (file names, cross-refs, git); the title is what makes it legible to someone without the backlog open. Expand project shorthand on first use in a given doc/message.

### Project shorthand glossary

| Term | Meaning |
|------|---------|
| `#NN` | Issue number → `docs/issues/issue-NN-{slug}.md`; the slug is its human title |
| `NN.X` | Sub-task X within issue #NN (e.g. `42.20`) — name it when referenced |
| `RS-01`..`RS-NN` | iOS regression scenario (end-to-end sim test), see `/regression` |
| `Track A/B/…` | A parallel stream of work inside one issue |
| `Ralph` | Retired overnight agent loop (stopped 2026-09-16); appears in older docs only |
| `mba` | The agent Mac (reachable via Remote Control) that builds iOS |
| `MCQ` | Multiple-choice question (vs. open/voice answer) |

## API Contract

**OpenAPI as source of truth.** FastAPI generates the spec; iOS Codable structs must match backend Pydantic models.

When changing API models:
1. Update Pydantic model in `packages/shared/` or `apps/quiz-agent/`
2. Verify OpenAPI spec: `curl http://localhost:8002/openapi.json`
3. Update iOS Codable structs to match
4. Run `/verify-api` to confirm sync

Live builds must keep working: CI (`Backend CI gate`) fails a PR whose spec (quiz-agent or quiz-pack-api) drops/renames an endpoint or response field, adds a required request field or a response enum value, against the newest `ios/*` tag of each marketing version (`infra/ci/openapi_compat.py`, oasdiff). Expand now, contract once no live build uses the old shape; a truly unused break goes in `infra/ci/openapi-compat-ignore.txt` with a reason; retire a version in `RETIRED_VERSIONS`.

## Testing

- **Backend:** `pytest tests/ -v` — mock OpenAI calls, use fixtures
- **iOS:** Unit test ViewModels with mocked services
- Test commands in CLAUDE.md quick reference table

### Beyond the happy path (#235 — tests beyond the happy path; founder, 2026-11-15)

Two bugs reached TestFlight build 87 because tests only met a server that answers at once and correctly. A PR is incomplete, and review flags it, when:

- **A bug fix has no test that fails without the fix.** Reported bug → failing test first → fix (Rule #2).
- **A new or changed network call in the app has no test for a slow answer and a failed one.** Hold the call in flight or apply a condition (`MockNetworkService+Conditions.swift`: slow, timeout, offline, dropped, server error, malformed); assert what the player sees and that they can leave. No wall-clock waiting: injected clock or a held call only.
- **A system callback is only ever tested through a stand-in.** New code that hands a handler to a system framework (pasteboard, audio, StoreKit, speech…) gets one test that runs the real call on the simulator, or a row marked device-only in `docs/testing/system-calls-coverage.md`.
- **A failure is swallowed silently** (`try?` or an empty `catch` around a call whose result the player is waiting for) without a comment saying why silence is right.

The rule the tests guard: under every bad condition the player sees progress or a clear error with a way out — never endless waiting, a screen without navigation, silent nothing, or a double charge.

## Delegation & models (founder, 2026-12-25)

Replaces the earlier model-routing, worker-size and escalation rules (#266 — agent workflow: move to Projects). The founder hands over big goals and does not read sessions step by step; how the work gets split is the agent's call.

- **Own the outcome.** Take the whole task. Decide yourself whether and how to delegate, which model and effort each part gets, and how many helpers run at once. There is no fixed worker size, model ladder or fan-out cap.
- **Brief a helper like a coworker:** the goal, why it matters, what done means, the limits. Not a step-by-step procedure.
- **Check a helper's evidence before relying on it.** Work that is costly to undo (architecture, data model, security) gets a look from fresh eyes that did not write it (`/design-soundness` for plans).
- **The budget is the subscription limit, not a per-task token count.** Read it yourself (`claude -p "/usage"`); near 85–90 % of a limit, bring the work to a safe state and stop.
- **User-facing text** (copy, translations, quiz questions) never goes to a small model. The question pipeline pins its own models; those change only with the founder's approval.
- Build and test output goes to a file; read only the failing part.

## Unattended routines (founder, 2026-12-25)

Scheduled upkeep may run without supervision: flaky tests, check duration, vulnerable libraries, dead code, stale rules and docs, branch cleanup. Every run ends in a pull request. A routine never changes how the app behaves for players, never touches production and never spends on paid APIs. Product work is not a routine.

## Config & Infrastructure

Prefer local and project-scoped config. Before recommending a cloud service or global config change, check whether existing local hardware or project-scoped config already covers the need.
Use `.claude/settings.local.json` for repo-specific settings, not `~/.claude/settings.json`.
Ground every infrastructure plan in the actual current state of existing machines and config.
