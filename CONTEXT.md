# Context

The shared domain language used in this codebase, in PRDs, in issue files, and in conversations with Claude. Use these terms exactly. Don't drift into synonyms — when a synonym sneaks into a PR or doc, rename it back to the canonical term.

This file is consulted by `/improve-codebase-architecture` — keep it accurate or that skill drifts with it.

## Product

**Trubbo**
Current product name. The iOS app and the App Store / TestFlight identity. Renamed from Hangs on 2026-07-07 (founder decision).
_Avoid_: Hangs (legacy), CarQuiz (legacy), the app, our trivia app.

**Hangs**
Legacy product name (2026-04-19 – 2026-07-07), renamed to Trubbo. Still appears in: bundle ID `com.missinghue.hangs`, URL scheme `hangs-test://`, logger subsystem, and internal-only Xcode target/module/scheme/folder names (`Hangs*`, `Theme.Hangs` component namespace). Do **not** rename any of those — stable identifiers. Everywhere else, use Trubbo.

**CarQuiz**
Legacy product name. Still appears in: Sentry org/project slug (`missinghue/carquiz`) and StoreKit product IDs. Do **not** rename either of those — they are stable identifiers. Everywhere else, use Trubbo.

**quiz-agent**
The monorepo and the FastAPI backend service inside it. Always lowercase, hyphenated. Backend runs at `api.trubbo.app` (Hetzner).

**Voice-first quiz**
The core experience: TTS reads the question, the user answers by speaking, evaluation happens server-side, the result is read back. Designed for hands-free use while driving.

## Quiz mechanics

**Quiz session**
A single play-through containing N questions. Server-side state in memory with a 30-minute TTL, written through to SQLite so active sessions survive a restart.

**Question**
A unit of content with prompt, expected answer, optional images/sources, difficulty, category, language. Backend Pydantic model in `packages/shared/`.

**Category**
The interest-based filter axis the app's picker exposes (2026-08 revamp, PR #39). Seven canonical ids — `science-nature`, `history`, `geography-world`, `movies-music`, `sports`, `food-everyday`, `entertainment` (added in #167) — defined in `CATEGORY_TAXONOMY` (`apps/quiz-agent/app/api/admin.py`) and mirrored by iOS `Config.categoryOptions`. Players see Zemepis / Geography for `geography-world`, Jedlo a pitie / Food & Drink for `food-everyday` (food and drink only) and Popkultúra / Pop Culture for `entertainment` (renamed 2026-11-21, ids unchanged). `general` is a retired id: generation never produces it and no picker offers it. Age is a separate axis (`age_appropriate`); fandom/themed content (Harry Potter, Disney, …) is pack material with free-form categories, reached via pack selection, never via this picker. Planned exception (#242 — extra categories on rotation, founder 2026-11-22): free themed categories with `extra-` ids and descriptive, brand-free names, served by the server and shown in the picker for a limited window. Distinct from **topic**, the free-text per-question label (e.g. "Space exploration") used by generation and analytics.

**Question type**
The five `QuestionType` values: `text`, `text_multichoice`, `audio`, `image`, `video`. Full taxonomy — data shapes, pattern→type routing, evaluation, and per-surface implementation status — in `docs/reference/question-types.md`. Use those exact identifiers; don't invent type names.

**Participant**
A player in a quiz session. MVP is single-participant. Multiplayer is post-MVP.

**QuizState**
The iOS state machine driving QuestionView. Transitions are gated by `validTransitions`. The probe `accessibilityIdentifier == "question.state"` exposes current state for UI tests.
_Avoid_: app state (too generic — that's `AppState`).

**Streaming STT**
Real-time speech-to-text via SpeechAnalyzer + SpeechTranscriber (iOS 26+). Default voice path. The user's device runs iOS 26+; SpeechAnalyzer is always active.

**Server STT**
OpenAI `gpt-transcribe` batch transcription of the answer on the backend, primed with the question (`apps/quiz-agent/app/voice/`). ElevenLabs Scribe left the answer path in #208.

**Confirmation sheet**
The `AnswerConfirmationView` that appears after the user finishes speaking. Lets the user edit the transcript, re-record, or confirm.

**Auto-confirm**
A timer that confirms an unedited answer after 3 s (`Config.autoConfirmWindow`), with no countdown on screen. It starts once the sheet listens for commands, at the latest 4 s after the answer was read back (#263 — beta feedback 2026-12-14).

**Barge-in**
Interrupting the question being read aloud to start answering early.

**Voice commands**
A small spoken grammar layered on top of the on-screen buttons (buttons always work as the fallback). Since 2026-11-22 it is four commands, each in the quiz language, screen-scoped: on the question "answer" opens the answer early (the Answer button's word), "repeat" replays the question, "next" skips it at once; "again" re-records on the answer sheet and retries / plays again on the error and set-end screens (and "next" moves on from the empty-answer sheet). Since 2026-11-24 (#243 decision 5) every round end (score, recap, daily challenge) asks "Znova, alebo domov?" and also takes a fifth command, "home", there only; on silence it asks once more, then waits. Silence confirms an answer; the sheet listens for "again" only and any other speech is ignored (#243 — voice navigation, confirmation, results). Each command has its own sensitivity: next strict, repeat lenient, again the most lenient (`VoiceCommandSensitivity.swift`).

## Question pipeline

**gen-verify-score pipeline**
The three-stage content pipeline:
1. **Generate** (`/generate-questions`) — Claude produces candidate questions.
2. **Verify** (`/verify-questions`) — fact-check against sources, populate `source_url` + `source_excerpt`.
3. **Score** (`/score-questions`) — rate on 5 quality dimensions, recommend approve / revise / reject.

The full pipeline is operational for **Group A**. **Groups B-E** are the remaining content tranches.

**Question group**
A tranche of questions generated together with a shared topic / difficulty profile. A, B, C, D, E.

**5 quality dimensions**
The scoring axes used by `/score-questions`. (Domain-internal; see the skill for definitions.)

**Review status × build channel (founder rule, 2026-08-28; reaffirmed 2026-09-04; amended 2026-09-10 by #177 — machine-approved review status)**
`review_status` on a **shared-corpus** question (`pack_id IS NULL`) encodes *whether it is vouched for*, by a human or by the machine gates — the state decides what serves, not who set it:
- `approved` — a **human** (founder) reviewed or rated it, **or** the machine gates cleared it with zero findings (#177). Served to every client, App Store included. `reviewed_by` says which: a human is `michal`, the gates are `machine:gates-v1` (`reviewed_by LIKE 'machine:%'`), and the version bumps whenever the gate set changes.
- `pending_review` — not vouched for: no human has seen it *and* some gate left a finding (or the evidence for one is missing — the #177 predicate `apps/quiz-pack-api/app/scoring/machine_approval.py` is fail-closed: non-EN, pack-scoped, no `source_url`, no pipeline provenance, unverified / low-confidence, `factcheck_tier != web`, or any persisted craft/undated/veto flag). Served only to TestFlight / dev installs (`session.build_channel == "testflight"`, see `apps/quiz-agent/app/retrieval/question_retriever.py`); an App Store client never gets it.
- `rejected` / `archived` — never served.

A custom-pack session is the exception: it scopes by `pack_id` and drops `review_status` entirely (first branch in `question_retriever.py`), so pack questions serve on every build channel whatever their status — the pack was ordered and paid for.

**Pack generation status** (#182, 2026-09-17): `question_packs.generation_status` — `generating` while the worker is still adding batches to an already-playable pack, `complete` once every round finished, `failed` when the order failed for good (what was persisted stays playable). The live backend reads it only when a pack retrieval comes back empty: `generating` → the session parks with `awaiting_question` and the client polls `POST /sessions/{id}/next-question`; otherwise the quiz finishes. A pack session's `max_questions` is the pack's `target_count`, set server-side.

Corollary (rewritten 2026-09-10, #177): only the **trusted CLI importer** may stamp `approved` without a human, because it reads the pipeline's own evidence. `apps/quiz-pack-api/scripts/import_questions_json.py` defaults to `--review-status auto` and decides per row; since #238 F6 (question QA gates, 2026-12-04) a row is `approved` only after passing gates-v2 on `--execute` (`app/corpus/qa_gates.py`), and `--review-status approved` is a gated approval request, not a stamp. Other explicit statuses still force every row (the quarantine lever). `POST /api/v1/admin/questions/import` (`apps/quiz-agent/app/api/admin.py`) stays human-gated and defaults to `pending_review`: its payload carries no `source_url` and no gate flags, so a machine verdict there would only mean "the caller claimed the gates passed". It is a **known open exception**: it still accepts `review_status="approved"` without gates (admin import, human use; to be gated or removed in a follow-up), so gates-v2 is the only machine path to `approved`, not the only route.

Re-import never promotes an existing row: the importer inserts `ON CONFLICT DO NOTHING`, so rows already in the corpus keep their status. Backfilling pre-#177 rows is a separate, deliberate call, not a side effect of an import.

**Question store**
Postgres + pgvector: canonical store for questions and their embeddings (`PgvectorQuestionStore`). ChromaDB is retired; never reintroduce it.

**SQLite ratings**
Persistent question ratings store, separate from the question store.

## Testing

**Regression scenarios (RS-NN)**
End-to-end UI scenarios in `docs/testing/regression-scenarios.md`. Each is a state-machine assertion: drive UI via XcodeBuildMCP + curl HTTP listener, assert state transitions, write per-run report. RS-01..RS-NN. Run via `/regression`.

**Per-run report**
Output of `/regression`, saved to `docs/testing/runs/<RS-id>-<date>.md`. Always ends with `VERDICT: PASS|FAIL`.

**HTTP listener / UI-test mode**
DEBUG-Local-only HTTP server bound to `127.0.0.1:9999` inside the iOS app. Lets the test runner inject mock STT events via curl. Replaces the broken `hangs-test://` URL scheme on iOS 26.3 sim.

**`--ui-test` flag**
Launch argument that puts the app into UI-test mode (mock services wired, HTTP listener active, mock data loaded).

**Pre-push smoke**
Lite RS-01 variant at `scripts/pre-push-rs01-smoke.sh`. Opt-in git hook installed via `scripts/install-pre-push-hook.sh`. Catches the failure mode where the HTTP listener stops binding.

**iOS schemes**
- `Hangs-Local` — points at `http://localhost:8002`
- `Hangs-Prod` — points at `https://api.trubbo.app`

**Question state probe**
`Text("...")` view with `accessibilityIdentifier("question.state")` exposing `QuizState` for UI test assertions. Pair with the status-pill fallback `question.statusPill` (AXValue) when the confirmation sheet overlays QuestionView.

## Process

**TODO**
`docs/todo/TODO.md`. Active work queue. States: `[ ]` todo · `[~]` wip · `[x]` done. Numbers continue the issue series.

**Issue file**
`docs/issues/issue-NN-{slug}.md`. Plan + history for sizable tasks. Header carries `**Triage:**` (machine-readable category + state) and `**Status:**` (human prose).

**PRD**
Product requirement doc in `docs/product/prds/<slug>.md`. Written from the conversation or an interview with the founder.

**Indices**
`docs/issues/INDEX.md` and `docs/product/INDEX.md` are dashboards. Updated by hand whenever an issue's `**Triage:**` line or a PRD status changes.

**ADR**
Architecture decision record in `docs/adr/NNNN-<slug>.md`. Created lazily by `/improve-codebase-architecture` when an architectural decision needs to be recorded so it isn't re-litigated.

**Wave 1/2/3 (crash elimination)**
Phases of crash work tracked under `project_crash_elimination` memory. Wave 1 + Wave 2 done; timer bug (open since 2026-04-15) is part of Wave 3.

**Fáza 5/6**
Slovak for "phase." Refers to the planned phases 5 and 6 of crash elimination work.

**ultrareview**
User-triggered multi-agent cloud review of the current branch (`/ultrareview`). User can launch; Claude cannot.

## Architecture vocabulary

For any architecture conversation, use the deepening vocabulary in `.claude/skills/improve-codebase-architecture/LANGUAGE.md`: **module**, **interface**, **implementation**, **depth**, **seam**, **adapter**, **leverage**, **locality**.

## Flagged ambiguities

- "CarQuiz" is still the legal identity in Sentry slug + StoreKit IDs; "Hangs" is still the legal identity in the bundle ID, URL scheme, and logger subsystem. Renaming any of those would break alert routing, in-flight purchases, or TestFlight/CI continuity. Resolution: those identifiers stay; everything user-facing is Trubbo.
- "Issue tracker" in mattpocock-skills documentation refers to GitHub Issues. **This repo has no GitHub Issues.** State lives in `docs/issues/issue-NN-*.md` files (`**Triage:**` line) and `docs/todo/TODO.md`. The `/triage` skill was archived 2026-10-14 (built for the retired Ralph loop); agents keep the `**Triage:**` line and INDEX current by hand.
- "AppState" vs "QuizState" — `AppState` is the iOS app-level singleton; `QuizState` is the per-question UI state machine. Don't conflate.
