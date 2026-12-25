# Quiz Agent — Monorepo

Voice-first AI quiz platform for hands-free trivia while driving.

Layout: `apps/quiz-agent` (FastAPI backend) · `apps/quiz-pack-api` (order/generation, issue #33) · `apps/ios-app` (SwiftUI) · `packages/shared` (Pydantic models).
Why split: `quiz-agent` serves the live quiz hot path (must stay fast/cheap); `quiz-pack-api` runs slow, LLM-heavy pack generation — separate deploys so generation load can never degrade gameplay.

## Tasks & Indices

- `docs/todo/TODO.md` — `[ ]` todo · `[~]` wip · `[x]` done. Check `[~]` items at session start. `/todo` to manage. Session handoff: `/handoff` (durable committed file — work crosses a session/day/machine) · `/summarize` (ephemeral copy-paste block — finishing today in a new window) · `/catchup` (resume from git diff after a break).
- Plan files for sizable tasks: `docs/issues/issue-NN-{slug}.md`, linked from TODO line.
- `docs/PRODUCT.md`, `docs/DESIGN.md`, `docs/SECURITY.md` — standing product, design and security principles (founder-approved 2026-12-25); read before product, UX or security work.
- `CONTEXT.md` — domain glossary, read before PRDs / issues / arch suggestions.
- `docs/product/INDEX.md` — PRDs with Draft / Approved / Shipped / Deferred status.
- `docs/issues/INDEX.md` — issues with `**Triage:**` state in header.

## Quick Reference

| Task | Command |
|------|---------|
| Install deps | `uv pip install -e apps/quiz-agent && uv pip install -e packages/shared` |
| Backend tests | `cd apps/quiz-agent && pytest tests/ -v` |
| Start backend (:8002) | `cd apps/quiz-agent && uvicorn app.main:app --reload --port 8002` |
| Quiz-pack-api tests | `cd apps/quiz-pack-api && pytest tests/ -v` |
| Start quiz-pack-api (:8003) | `cd apps/quiz-pack-api && uvicorn app.main:app --reload --port 8003` |
| Lint/format | Python: `uvx ruff check` · Swift: `swiftformat` (both auto-run on Edit/Write via PostToolUse hook) |

Stack-specific commands (iOS build / test / schemes, backend deploy) live in the rules files below.

## Output

**Short output is a standing constraint (founder, 2026-07-05; reworded 2026-12-25: the scarce thing is the founder's attention, not tokens).** Default output = tight, scannable markdown reply: lead with the outcome, cut anything that doesn't change what the reader does next, no dev-logs, no restated context.

**HTML artifacts only on explicit request** (user asks for a report/dashboard/recap) or when the content is genuinely visual (status board, dependency diagram). Never hand-write the HTML shell: write the content as plain markdown, then wrap it via `uv run scripts/md2report.py <in.md> [out.html]` — dark theme, sticky TOC, tables, `<details>`, status badges (`<span class="badge ok|warn|bad|info">`) come from the template. Output lands in `docs/artifacts/<slug>.html` (gitignored); reply `open <path>`. **MD = persistent. HTML = throwaway.**

**Founder decisions go on a decision page, not in chat (founder, 2026-11-21).** When a session needs the founder's product/UX judgment, has any question about the product or a change to it, has variants or screenshots to show, or has two or more questions, run `/decide` (the skill holds the how). The chat reply is then ≤ 3 lines. **No exception for a quick question (founder, 2026-12-17):** whenever the session needs anything from the founder (a decision, an answer, an approval, an action), it goes on an opened page; a question written only in chat does not count, the founder does not see it. A session with nothing to decide or look at ends with the normal short reply.

**Every page for the founder is commentable (founder, 2026-12-14).** Both templates (`md2report.py`, `decision_page.py`) let the founder comment on any block, on any selected text, and in a field right under the summary; the comments come back in the pasted block as `Komentáre:` lines, each quoting what it refers to. So: open every page with a short summary, build pages only through the two templates (a hand-written page loses commenting; extend `scripts/page_comments.py` if a block type is missing), and treat each comment as an instruction: act on it or answer it, never re-ask.

**Length caps (fail loud, don't silently exceed):**
- Issue plans `docs/issues/issue-NN-*.md` — ≤ ~300 lines; link research/artifacts instead of inlining them.
- Handoffs — ≤ ~80 lines.
- Reviews — report confirmed findings only (`file:line` + one-line fix); no full audit-trail/"ledger" documents.
- If a cap genuinely can't hold, split at a clean boundary and say so.

## File Placement

New files go in their typed home — never at repo root, never as plan/research docs inside an app.

- **Repo-root docs:** only `README.md`, `CLAUDE.md`, `CONTEXT.md`. (Out-of-scope root entries that stay: `pyproject.toml`, `uv.lock`, `skills-lock.json` (agent skills installer lock, must stay at root), `.env*`, `chroma_data/`, `infra/`, `design/` — `design/quiz-agent.pen`, the Pen file, no longer in use.)
- **Apps:** each `apps/*` keeps exactly one `README.md`; no plan/research/setup docs inside app source.
- **Everything else under `docs/` by type:** issues → `docs/issues/` · research → `docs/research/` · HTML reports → `docs/artifacts/` · handoffs → `docs/handoffs/` (archive old ones in `docs/handoffs/archive/`) · test runs → `docs/testing/runs/` · setup guides → `docs/setup/` · design → `docs/design/`.
- **Outdated docs** → `docs/archive/<area>/`, never deleted ad hoc (git history is the safety net).

## Behavioral Rules

These rules apply to every task in this repo unless explicitly overridden.
Bias: caution over speed on non-trivial work. Use judgment on trivial tasks.
Keep per-task output tight; manage context per Rule #12.

### 1. Minimal Footprint
State assumptions explicitly. When readings differ materially, surface them per Rule #13 instead of silently picking one; routine judgment calls you make yourself. Push back when a simpler approach exists.
Write the minimum code that solves the problem — nothing speculative, no features beyond what was asked, no abstractions for single-use code, no error handling for impossible scenarios. Would a senior engineer call this overcomplicated? If yes, simplify.
Touch only what you must. Don't "improve" adjacent code, comments, or formatting; don't refactor what isn't broken. Match existing style and conventions even if you disagree — conformance > taste; if a convention seems harmful, raise it separately rather than forking silently. Every changed line should trace directly to the user's request.

### 2. Goal-Driven + Fail Loud
Define success criteria and loop until verified. Transform tasks into verifiable goals (e.g. "fix bug" → "write a failing test, then make it pass"); strong success criteria let you loop independently.
Fail loud. "Migration completed" is wrong if records were silently skipped; "tests pass" is wrong if any were skipped or UI wasn't verified. Default to surfacing uncertainty, not hiding it.

### 3. Communication
Answer the exact question first, then expand only if it helps. Lead with the answer in whatever form fits the question, and address the user's stated constraint directly (e.g. "what is X" wants a definition; "how do I do Y given Z" wants Z handled). Don't surface adjacent scenarios, future states, or implementation details unless necessary.
Explain at the conceptual level — what technology or approach, and why, not how it's coded. Never include code snippets, SQL, or implementation abbreviations unless explicitly asked.

### 4. Surface conflicts, don't average them
If two existing patterns contradict, don't blend them.
Pick one (more recent / more tested), explain why, flag the other for cleanup.

### 5. Read before you write
Before adding code, read the file's exports, immediate callers, and shared utilities (esp. `packages/shared`).
"Looks orthogonal to me" is the most dangerous phrase in this codebase.

### 6. Tests verify intent, not just behavior
Every test must encode WHY the behavior matters, not just WHAT it does.
A test that can't fail when business logic changes is wrong.
Snapshot tests: assert the *meaningful* part of the snapshot.

### 7. Checkpoint for recoverability
On multi-step work, keep state durable enough that a fresh context could resume — update `docs/issues/issue-NN-*.md` and `docs/todo/TODO.md` at meaningful milestones, not after every step. If you lose track, stop and restate.

### 8. Commit, Ship and Deploy Autonomously
Commit at every natural checkpoint without asking for permission — incomplete downstream subtasks do not block a valid commit.
Deploy the backend autonomously as soon as a testable increment exists; don't wait for the full feature to be complete.
**TestFlight builds are on-request only (founder, 2026-07-30):** trigger one only when the founder explicitly asks for it — typically right before an on-device test — never as a routine end-of-run/session step. Do not list "trigger TF build" as a follow-up task either; the founder requests it when they go test.
Push the branch, open the PR, address the review and squash-merge autonomously per the PR workflow in `.claude/rules/shared.md` — never push straight to `main`. Ask before destructive git operations only (force-push to shared branches, reset --hard, amend, history rewrites). When in doubt, act rather than defer.

### 9. Pivot When Approach Is Rejected
When a user reports that an approach failed or explicitly rejects it, do not re-offer the same approach in different syntax.
Pivot immediately: execute the step directly via available tooling, or ask once whether the user wants you to take over.
Interpret "I can't do this" or "it doesn't work" as a handoff request — act rather than explaining the technical cause.

### 10. Verify Before Stating Constraints
Treat claims about available software versions, UI option locations, and tool accessibility as hypotheses, not conclusions.
Before stating a constraint as final (e.g., "X is the maximum version", "this option is at Settings > Y"), either verify it or flag it as unverified.
When diagnosing a failure, confirm that a suggested workaround is not itself blocked by the same root cause.

### 11. Proactively Surface Cost & Infra Optimizations
When you notice an optimization the user hasn't asked for — consolidating fragmented services/keys/billing, cheaper or simpler tooling, a unified gateway, reducing per-task token spend, removing duplicated infra — flag it briefly and unprompted.
Keep it brief enough not to derail the current task — roughly "worth considering: X, because Y, tradeoff Z". Only raise it once per distinct opportunity, and respect prior decisions (don't re-pitch something already declined).
Examples worth flagging: multiple provider keys/bills for one logical capability, paying for a managed service that local/project-scoped config already covers, an obviously cheaper model for a low-stakes call.

### 12. Context Discipline
Delegate bulk reading/searching to subagents so raw file contents don't accumulate in the main context. Scope work so it stays navigable; use judgment on size rather than a fixed token cap — don't pre-emptively fragment work that fits one context.
If a task genuinely won't fit, split it at a clean boundary, commit what's valid, and write a handoff via `/handoff` so a fresh session can resume without re-explaining context. Surface that you did this — never silently push past a limit.

### 13. Ask the User Sparingly, In-Session, With Full Context
Keep going while a step doesn't need the founder; stop only when you can't continue without them, or before anything destructive. A turn that ends in text alone is a progress report, not a done-state — finish the whole task you were given.
Before asking the user for anything — a decision, an answer, or an action for them to perform — first confirm you genuinely can't resolve it better yourself from the code, conventions, or a sensible default. Most questions never need to reach them: decide what you can, state the assumption, and proceed.
**Always decide product matters *with* the user** (UX, scope, feature behavior, monetization, vision) — these need their input even when a reasonable default exists.
When you do need them, **ask on an opened `/decide` page** with enough context to answer without digging (founder, 2026-12-17: every ask, a single quick question too; never only in chat). Never bury a question for the user inside a plan/issue/handoff doc where it gets lost — surface it live.
When the user must perform an action outside the code (set a secret or API key, change a console/dashboard setting, run an auth or login flow), give **exact, numbered, step-by-step instructions** and assume zero prior knowledge — they rarely know how on their own.

## Rules files

- `.claude/rules/shared.md` — Git workflow, API contract, testing (always loaded)
- `.claude/rules/ios.md` — iOS patterns, schemes, build commands (lazy: `apps/ios-app/**`)
- `.claude/rules/backend.md` — Python/FastAPI, deploy pointers (lazy: backend paths)

## Compact instructions

When summarizing a long session, keep: the task goal and its done-criteria, founder decisions made this session (verbatim if short), open questions, files changed with branch/PR numbers, and failed approaches with why they failed. Drop raw tool output and superseded plans.
