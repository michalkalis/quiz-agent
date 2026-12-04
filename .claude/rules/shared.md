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

## Model Routing (token economy)

Advisor/orchestrator pattern via native `Agent`/Workflow `model` only — no third-party plugins or hooks.
Bulk work (reads, searches, mechanical edits, tests) → Sonnet/Haiku subagents. Frontier only at decision points: planning, architecture, security, verify-before-done, or after 2+ failed attempts. For multi-file work let frontier plan, cheap workers execute.
Session driver: **Opus 5.5 at `high` effort** (founder, 2026-09-24; set in user `modelSettings`). Per-turn depth: `/effort` or `ultrathink` — changing effort keeps the prompt cache, switching models does not.

### Implementation workers (founder, 2026-12-03)

Measured 2026-11-17..12-03: Opus workers handed a whole feature were ~half of all tokens. A worker re-reads its entire context on every step, so cost grows with steps × context size.

- **Sonnet by default**, working from a written plan by the driver (files, done criteria, limits). An Opus worker only after a Sonnet worker failed on the same task, or for genuinely hard work (concurrency, audio pipeline, data model, security).
- **One worker = one small task** (one issue step, one PR). Never a whole multi-step feature in one worker.
- **Fresh worker instead of a long one.** Past ~150 steps or ~150k context the worker stops and returns a ≤ 20-line state (done, left, branch); a fresh worker continues from it.
- **Bulk output stays out of context.** Build and test output goes to a file; read only the failing part.
- **User-facing texts are Opus at minimum** (writing, translating, copy review, the PR copy check): Sonnet is not good enough there.

### Escalation ladder (founder, 2026-09-24)

Delegation is decided first (does this belong in a cheap subagent?), frontier tier second. **Opus 5.5 does all frontier work by default**: it matched Fable on published evals at well under half the price.

Escalate in this order, never skipping a rung:
1. Opus 5.5 at `high` (default).
2. Same task at `xhigh`/`max` (`/effort`, or `ultrathink` for one turn).
3. **Fable** (never the session default) only when: Opus has failed twice on the same problem even at rung 2; or deep multistep research / an hours-long unattended task that ends in a finished document; or the founder asks for it.

Important plans (architecture, data model, anything costly to undo) get an **independent fresh-context review** (Opus subagent, `/design-soundness`) before implementation — a second pair of eyes buys more robustness than a pricier model.

**Prompting differs by model:** Opus 5.5 wants **brakes** (what done means, explicit limits; no "think carefully"). Fable wants **goal + constraints + why**, not a procedure, and an explicit "finish the whole task".

### Working with subagents

- **Verification only from a different pair of eyes** (security review, plan review, adversarial checks) — never self-check boilerplate.
- **Keep the fan-out narrow.** Roughly ≤ 3 concurrent subagents per step; go wider only deliberately (a `/regression` sweep, a broad audit).
- **Delegate for context, not for prestige.** Spawn one when the work would dump bulk file contents into the main context (Rule #12) or genuinely runs in parallel; check its evidence before accepting it.
- **Give subagents a tight output contract** — what to return and how long (findings only, `file:line` + one-line fix).
- **Match model to job explicitly.** Every `Agent` call passes `model`; unstated inherits the driver.

## Config & Infrastructure

Prefer local and project-scoped config. Before recommending a cloud service or global config change, check whether existing local hardware or project-scoped config already covers the need.
Use `.claude/settings.local.json` for repo-specific settings, not `~/.claude/settings.json`.
Ground every infrastructure plan in the actual current state of existing machines and config.
