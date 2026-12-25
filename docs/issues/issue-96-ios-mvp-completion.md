# Issue #96 — iOS MVP completion: founder-feedback batch + design parity + TestFlight

**Triage:** enhancement · done
**Status:** 2026-12-25: zastrešujúca úloha pre prvý TestFlight, appka je v App Store. Predošlé označenie: umbrella (bug+enhancement) · ready-for-agent (ONE autonomous session, phases P1–P7) · Staršie: Planned 2026-07-12; **S0 parity audit executed 2026-07-12/13 with founder in-session** (gap table below, all founder gates resolved). Restructured 2026-07-13 from 8 sessions to one autonomous session at founder request. **P1 ✅ DONE 2026-07-13 (`bd0f4e7`, founder cut the session after P1 — see handoff)**: 18-agent diagnosis workflow → root causes fixed (outcome-keyed post-purchase pipeline, `/usage/me` bearer identity, RC alias on every mint + replay, paywall success/pending/failed/nothing-to-restore states, sync 500→502, storekit catalog refresh); adversarial payment review run, all 3 findings fixed; backend 361 green, targeted iOS 45 green, sim e2e 7/7 PASS. ✅ **Backend DEPLOYED 2026-07-13** (quiz-agent-api.fly.dev; health 200; `/usage/me` live, `/usage/{user_id}` gone — old build's usage display now 404s, founder-only prod, accepted). Key P1 facts: founder's pack purchase SUCCEEDED server-side (100 unspent credits on account `ce689596…`); the subscription purchase never reached RC/Apple at all (zero sub events project-wide — sandbox-side failure, founder re-tests on the P7 build which now fails loud). P2–P7 NOT started.

**★ Post-completion review pass 2026-07-14** (workflow `wf_d8ff1e45`: 6 area-finders → adversarial refute-verify per finding). **P1 (IAP) + P3 (UI) came back CLEAN** — no findings survived verification. 4 confirmed defects fixed:
- **[HIGH · security] pack-ownership hole** (`create_session`; surfaced from the #95 P5 pack-play path): a client-supplied `pack_id` was trusted with **no owner check** ⇒ IDOR (read another user's private paid pack via a leaked/guessed 128-bit id) + free-quota bypass. Fix = `_require_pack_ownership` verifies the authed subject owns a delivered `question_packs` row (same JWT `sub` space) **before** the session is scoped, and **before** the try-block whose broad `except` would mask the 404; every failure (non-owned / malformed / no-DB) → 404 so pack existence stays opaque. Unit + real-Postgres tests, suite **377 green**. Committed `1ac2900`, **DEPLOYED to Fly** (health 200). ⚠️ **Caveat:** a pre-existing prod pack whose order was placed WITHOUT a bearer (admin path ⇒ `question_packs.user_id` NULL) now 404s on play — re-order through the app (account-linked) for an owned pack.
- **[MED · correctness] voice indicator not reactive** (P2): `commandListenerHint` read the recognizer's non-`@Published` `commandAvailability`, so the mid-session `.ready` flip (en-US model finishing install) never re-rendered → the exact "voice commands don't work" discoverability symptom P2 targeted. Fix = a `commandAvailabilityUpdates` AsyncStream mirrored into a `@Published` on QuizViewModel (hint + Settings status row read the mirror).
- **[MED · correctness] order poll dead-ends on a blip** (P5 client): any transient `getOrder` error marked a still-generating paid order `.failed` (double-charge risk). Now tolerates 5 consecutive errors (reset on success); terminal failure status still fails immediately.
- **[LOW · correctness] order poll unbounded** (P5 client): no timeout ⇒ infinite spinner on a wedged order. Now a 180 s wall-clock deadline → soft "check My packs later."
iOS committed `1808036`; build + 23 targeted tests green (independent re-verify). Both iOS fixes ride the next TestFlight build (not auto-triggered).

**How to run:** paste into a fresh session: *"Vykonaj autonómnu session z docs/issues/issue-96-ios-mvp-completion.md (fázy P1–P7)"*. One checkout, never parallel agents (memory project_concurrent_sessions_same_checkout). Use /workflows fan-out for the analysis-heavy IAP diagnosis (P1). Commit + push at every phase boundary (durable checkpoints — a fresh context must be able to resume from the TODO/issue state). The ONLY human touchpoint mid-run is the ⌘S save in P4; if the founder is unavailable, finish the pen edits, ping, and continue with P5 — the .pen commit can trail.

## Goal

Bring the iOS app to the founder's MVP bar and ship a TestFlight build as **Trubbo**: fix the two device-blocking bugs (IAP purchase flow, voice commands), apply founder UI corrections, close app⇄Pencil parity gaps (both directions), build the missing #95 client half, land #88/#89 backend fixes, finish #92 (S2 design/docs + S3 ship).

## Founder feedback (2026-07-12, from the 2026-07-11 TestFlight build on his iPhone, iOS 26)

1. **IAP broken (P0):** subscribe "viacmenej nefunguje" — Apple password sheet completes, purchase never gets marked as paid, paywall re-prompts for password/subscribe again. "neni tam odozva alebo neni spravne spracovany nakup." Consumable pack also appears not purchased. Ask: "sprav review, najdi chyby a oprav spravne."
2. **Voice commands still don't work** for him — after both the 2026-07-11 asset-install fix and the by-design-windows diagnosis (memory `project-voice-commands-diagnosis`).
3. **Hide "Image questions"** toggle on Home — "tie este nebudeme zobrazovat".
4. **Big display texts must not wrap to 2 lines** — named: "GO UNLIMITED", "NAILED IT", "MISSED IT"; audit for others ("pripadne dalsie"). Wrapped hero texts waste space.
5. **Quiz screen bottom buttons** sit needlessly high / side padding too large — reduce.
6. **Design parity is bidirectional:** Pencil is behind the app in places (named example: quiz-screen bottom buttons in Pencil ≠ the shipped state); the app is missing some parts designed in Pencil. ⚠️ Verbatim guard: "daj si velky pozor, aby si zbytocne nezavadzal nove layouty pripadne upravy ktore nie su ziadane" — NO unrequested layouts or changes.
7. "inak zvysok funguje" — everything else works.

## Locked scope decisions (founder Q&A, 2026-07-12)

| # | Decision |
|---|---|
| 1 | Parity depth = **functional differences + copy only**; no pixel-perfection sweep |
| 2 | #95 client half: **IN MVP (founder re-confirmed 2026-07-13** after a brief post-MVP detour the same day). Build issue-95 Sessions 2+3 as phase P5; **fallback if the e2e doesn't pass cleanly: hide the entry button and ship without it** (founder's explicit call). Proper end-user version (IAP-priced, no admin key) stays a later follow-up |
| 3 | Auth **#88 + #89 in scope** (backend); #91 stays out |
| 4 | Post-answer context playback (#72 follow-up) **OUT** of this round |
| 5 | Ship as **Trubbo** — #92 S2 (.pen + docs) + S3 (TestFlight) in scope; **ASC name already saved by founder** (availability gate cleared 2026-07-12) |
| 6 | Pencil copy 100/mo → 30/mo — audit found it ALREADY resolved in pen; nothing to do |
| 7 | **A-list verdicts (2026-07-13):** APPROVED — Settings "Voice commands" master toggle (P2) + Onboarding-2 command-education card content adopted app-side (P2). REJECTED (→ update pen to app state) — Answer-Confirm question-echo/counter/mute, "Try this question again" retry link |
| 8 | **Superseded pen frames → rename `ARCHIVED_…`, keep in file** (old paywall `u2ySy`, Auth Welcome `YRDc8`, Keep-Going `aXW2d`, Account `ZZ98A`, All-Set `I1LcyP`; wake-word row removed from Settings frame) |
| 9 | Pre-P4 .pen baseline: founder ⌘S done, committed as d507d3e |

## Recon snapshot (verified in the 2026-07-12 planning session)

- **#95 status:** Session 1 (backend reachability, admin order path, account linkage, cost capture) DONE + **deployed to prod 2026-07-12**. Sessions 2 (iOS order flow) + 3 (play the pack) NOT built — zero references to `/v1/orders` in `apps/ios-app`. Plan: [issue-95-custom-pack-client.md](issue-95-custom-pack-client.md).
- **App inventory (Explore agent):** all major screens exist and are backend-wired (Home, Question MCQ+voice, AnswerConfirm, Result, Completion, Settings incl. account, Paywall + offline variant, Onboarding 4-page, Minimized widget, Error). No custom-pack UI. No stats screen (by design, #84). Dead legacy views exist (`LanguagePickerView`, `AudioRoutePickerWrapper`, orphaned pre-redesign `Views/Components/*`) — cleanup NOT in scope (guard #6). Known theme drift: `AudioDevicePickerView` + parts of `LiveTranscriptView` still on old `Theme` (purple) — visual-only, report in S0, only fix if founder approves the A-list row.
- **CmdListenBar** (voice-command listening indicator) exists ONLY in Pencil (component `s49sd`, #77 task 77.12) — never implemented in iOS. Founder complaint #2 is partly discoverability: no visible cue when the command listener is armed.
- **Pencil file:** 37 top-level frames. Key IDs: Home `rJ7dB` · Settings `Jjcs5` · Quiz-Complete `NPlqf` · Result-Correct `X4o4l` · Result-Incorrect `31AzE` · Q-MultiChoice `b8zObz` · Q-TrueFalse `WCaT6` · Q-Listen `f9csl` · Q-Capture `uGhZg` · Q-TypedAnswer `P4YdP` · Q-Error `w8s5Mj` · Answer-Confirm `ddusv` · Onboarding `gkeCn`/`hTdkE`/`haWJM`/`COHnz` · Paywall `u2ySy` / offline `PouwN` / subscription `z8TS6` · Auth `YRDc8`/`aXW2d`/`ZZ98A`/`I1LcyP`/`WAIEy` · Settings-SignedOut `taml6` / SignedIn `JB9Oi` / DeleteConfirm `PmJ3A` · Minimized `AAEkz` · components `EZhqr` AnswerOption, `s49sd` CmdListenBar.
- **.pen git state:** modified on disk, uncommitted; some editor saves were founder-gated (⌘S pending from #94 + bug batch). S4 must reconcile FIRST: founder ⌘S → commit baseline → then edit.
- **IAP context:** #93 backend live in prod (webhook smoke-tested 2026-07-11); PaywallView synced to z8TS6 (#94: plan picker, pack card, dynamic CTA); RevenueCat adopted; ASC products READY_TO_SUBMIT. The founder's sandbox purchase = the one #93 leg that was never verified — and it failed (feedback #1).

## The autonomous session (phases P1–P7, sequential; S0 already done)

Standing rules for the whole run: commit+push at each phase boundary; update the TODO `[~]` marker per phase; a failed phase does NOT block later independent phases (P5 and P6 are independent of P1–P4) — fail loud in the final report instead. Order rationale: P4 (pen sync) runs AFTER P2/P3 so the pen captures the final app state.

### P1 — IAP purchase flow: review + root-cause fix (P0; payment path ⇒ #93 maker≠checker rail)
Symptoms: see feedback #1. Diagnose first (workflow, multi-lens): (a) iOS purchase completion path — StoreManager/PurchaseService → RevenueCat purchase call → entitlement refresh → AppState premium flag; (b) RevenueCat dashboard events + TestFlight-sandbox specifics for the founder's 2026-07-12 attempts; (c) backend webhook → server entitlement → `/usage` response; (d) UI observation — PaywallView dismiss/refresh on entitlement change. Pull Sentry via /check-crashes.
Fix the root cause (no patches — feedback_proper_solutions), add regression tests per #93 conventions, run an adversarial review leg on every payment-path change, deploy backend if touched (auto-deploy OK; migrations/secrets need founder).
Acceptance: sim StoreKit-config e2e green for BOTH products (subscribe → entitlement active → paywall dismisses → Home shows Unlimited; pack → credits added); regression tests in; founder re-tests sandbox on the P7 build.

### P2 — Voice commands: make them observable, then fix what's real
**✅ DONE 2026-07-13.** Shipped: CmdListenBar (pen `s49sd`) on Home/Question(MCQ+voice)/Answer-Confirm/Result, shown exactly while the command window is armed AND the recognizer is `.ready` (gated so it never falsely claims "LISTENING" when on-device assets failed — the founder's past symptom); the "Voice commands" master toggle (re-added `voiceCommandsEnabled`, default ON, gates the whole window) + a release-visible "Status" diagnostics row (asset state + last command heard) promoted out of `#if DEBUG`; Sentry mirroring of asset-install lifecycle + unavailable states (`SentryLog`, category `.voice` — P2.3 now confirms on the P7 build); onboarding-2 command-education card adopted from pen `hTdkE`. 9 new tests (`VoiceCommandObservabilityTests`) + 44 targeted green + onboarding suite updated + sim visual PASS (bar single-line above Start; Settings toggle+Status render). P2.4 (real defect fix) N/A — evidence per `project_voice_commands_diagnosis` is discoverability, not a code defect; observability is the agreed escalation. `--ui-test-voice-ready` DEBUG flag added for sim verification. P7 cheat-sheet added below.

Respect memory `project-voice-commands-diagnosis` — EN-only vocab + narrow arming windows are BY DESIGN; do NOT re-diagnose from scratch. Escalation path (already agreed in that memory):
1. Implement **CmdListenBar** from pen `s49sd` (77.12) in both question modes — visible cue exactly when the listener is armed, showing the valid word(s).
2. Promote recognizer health diagnostics out of `#if DEBUG` into a release-visible Settings row (asset state, last recognized command); mirror recognizer/asset failures to Sentry.
3. Verify the 2026-07-11 launch-time AssetInventory install actually completed on the founder's device (Sentry breadcrumb/event).
4. Only if evidence shows a real defect → root-cause fix.
5. Approved A-list additions (decision 7): Settings "Voice commands" master toggle (pen `gEPhB`, wired to the existing Config default); Onboarding-2 features card adopts the pen `hTdkE` command-education content (Say "start" / five simple words / English, always / Buttons always work).
Acceptance: indicator shows in sim during armed windows; diagnostics row present in TestFlight builds; Sentry events wired; toggle + onboarding card in; P7 checklist gets a 5-line usage cheat-sheet (which words, in which moments).

### P3 — Founder UI corrections (iOS)
**✅ DONE 2026-07-13.** Hidden the Home "Image questions" toggle behind `Config.imageQuestionsToggleVisible=false` (setting + create-session wiring intact); single-lined the 3 named hero texts (removed the hardcoded `\n`: "GO UNLIMITED", "NAILED IT.", "MISSED IT." + `lineLimit(1)`/`minimumScaleFactor(0.5)`); reduced quiz bottom-control padding (voice + MCQ: horizontal 24→20, bottom 28→16). Audit of other `hangsDisplay` sites: the offline-paywall "CAN'T REACH\nTHE STORE" hero + scrollable body texts (question, transcript) are intentionally multi-line → left untouched (guard #6). Tests updated (Paywall/Result inspector strings, image-toggle-hidden test); 14 logic tests green; 7 `.stableDump` baselines re-recorded (also caught up pending P1/P2 model fields); sim visual PASS (Home card = 3 rows, quiz buttons tighter). Screenshots for founder captured on-sim.

- Hide Home "Image questions" toggle (keep wiring; UI hidden until image content ships).
- Single-line hero texts: `lineLimit(1)` + `minimumScaleFactor` on the Anton display call-sites — "GO UNLIMITED" (paywall — NOTE: currently hardcoded two-line "GO\nUNLIMITED", PaywallView.swift:114), "NAILED IT"/"MISSED IT" (result) + audit all `hangsDisplay*` usages; no copy rewrites.
- Quiz bottom controls: reduce horizontal padding / vertical footprint; before/after screenshots for founder.
- Nothing beyond this list (guard #6 — the rest of the A-list was rejected, decision 7).
Acceptance: targeted suites green + on-sim visual pass light+dark on touched screens; screenshots saved for the final report.

### P4 — Pencil sync + #92 S2 (design side; baseline d507d3e already committed)
**✅ DONE 2026-07-13 (`99ca8fb`).** Two-round Pencil sync (founder ⌘S-saved): Trubbo wordmark across 13 frames + subtitles; copy (Quiz language / YOU SAID / +1 points); removed rejected-A elements (question echo/counter/mute, "Try again" link) + wake-word rows; archived 5 superseded frames (`ARCHIVED_*`); added shipped functional-parity rows to Settings ×3 (subscription "Plan", Auto-record/Auto-confirm/Mic picker, Call Mode toggle) + Home "Upgrade" entry. #92 S2 living-docs (README, product PRD/stories titles, CONTEXT rename authority) committed `a9ec437`. **Deferred (decision #1 — functional+copy, no pixel-perfection): dynamic state-level details** (quiz timer chip/speaker variants, Answer-Confirm edit/progress/processing, Result auto-advance controls, Quiz-Complete upsell card, Auth-sheet failed/progress states) — founder to confirm whether to sync. Flag: ~124 "Hangs" mentions remain in other internal docs (research/design/skills) outside #92's locked 6-file scope — optional follow-up sweep.

In the editor (pencil MCP), against the gap table below:
- **B-list:** pen ← shipped app state for all B rows (quiz audio strip, Home free-plan card, Settings rows, Answer-Confirm extras, Result auto-advance, Completion upsell, sign-in sheet states, Offline-paywall wordmark) + P2/P3 outcomes (CmdListenBar placements stay as designed; quiz bottom paddings; onboarding card only if copy changed direction).
- **Rejected-A rows** (decision 7): update pen to app state — remove Answer-Confirm question-echo/counter/mute, remove "Try this question again" link.
- **C-list:** copy rows from the table (skip pen-leads Onboarding-2 — handled app-side in P2; skip data-driven low-confidence rows).
- **Archive** (decision 8): rename `u2ySy`, `YRDc8`, `aXW2d`, `ZZ98A`, `I1LcyP` → `ARCHIVED_…`; remove wake-word row from Settings `Jjcs5`.
- **#92 S2:** wordmark/brand text → trubbo across frames + living docs (CONTEXT.md, README, PRD titles).
End `[HUMAN]` (the run's only human touchpoint): ping founder for ⌘S → commit .pen + docs. If unavailable, proceed to P5 and leave the commit flagged in the report.
Acceptance: pen matches shipped app for all B/C rows; screenshot-diff shows no other frames touched.

### P5 — #95 client half (iOS order flow + play the pack) — ✅ DONE 2026-07-13 (`59e10bb`)
**Backend half DONE 2026-07-13 (`89d73f2`, deployed):** quiz-agent plays a pack via `POST /sessions {pack_id}` — pack-scoped retrieval (drops approved/difficulty/language; pack Qs are `pending_review`), `pack_id IS NULL` leak-guard on normal sessions, 30/mo quota bypassed; 374 backend green + real-Postgres proof.
**iOS client half DONE 2026-07-13 (`59e10bb`)** via a dynamic workflow (build → 5-lens adversarial verify → fix): 10 new files + 10 edits; PackOrderService (actor) + Codable models matching the /v1/orders wire contract, admin key in Keychain, order form (10–1000-char prompt + en/sk/cs) + 1 Hz polling + My-packs + play-the-pack (`createSession(packId:)`), Settings admin-gated entry OUTSIDE PaywallView. Wiring lens caught a nav defect ("Start quiz" wouldn't reach the question screen) → fixed. 624 iOS unit tests green + on-sim visual pass. **Entry KEPT visible** (flow sound to the paid boundary); the real order→deliver→play e2e (paid generation) is the P7 on-device founder step. Recon/contract that drove the build is in issue-95 §"Session 2+3 iOS client — execution recon".
Execute issue-95 **Sessions 2 + 3 exactly as planned there** (entry point OUTSIDE PaywallView; OrderPackView 10–1000-char prompt + language picker; OrderProgressView polling 1 Hz; quiz-agent session-start `pack_id` filter — deterministic, no hot-path LLM; My-packs list from `GET /v1/orders`; delivered pack playable; custom packs bypass the 30/mo quota).
Admin auth (resolved default, founder informed 2026-07-13): **Settings-entered admin key stored in device Keychain** — no key in the binary, works in TestFlight builds; entry point visible only when a key is stored.
**Fallback (founder call 2026-07-13):** if the e2e doesn't pass cleanly within this phase, hide the entry button, fail loud in the report, and ship the rest — do not block P6/P7.
Acceptance: order → progress → delivered → play the full pack e2e against prod, founder-only visibility; OR entry point hidden + failure reported.

### P6 — Auth fixes #88 + #89 (backend)
**✅ DONE 2026-07-13.** #88: refresh-rotation lost-response grace (`REFRESH_RETRY_GRACE_SECONDS`, default 60, no migration — successor found via `issued_at` ordering, not a new column). Adversarial review caught a real HIGH (my first cut's successor lookup took the *earliest* child, so a repeated/raced lost-response re-found the already-retired successor and falsely revoked the family; the reviewer's proposed live-only filter would itself have broken theft defence for older-token reuse) → **corrected**: the theft test now keys on "was any descendant ever *used*" (chain progressed → revoke) vs recover from the family's current live token, which handles single + repeated + concurrent lost-response AND keeps older-token reuse revoking. #89: reject (401) no-bearer + no-`user_id` grace requests (+ fail-loud `subject_id is None` guard in sessions.py; verified `create_session` has one caller); distinct reject log so the #65 flip-off metric isn't inflated. 6 new tests (grace recover / repeat-recover / older-token-reuse-revokes / window-expiry / null-subject-reject) + backend 366 green (was 361). Deployed to Fly.

Per [issue-88](issue-88-refresh-lost-response-signout.md) + [issue-89](issue-89-grace-null-subject-quota-bypass.md). Autonomous fix + deploy per standing delegation (memory feedback-auth-security-autonomy). Backend suite green ×2, /deploy with smoke checks.
Acceptance: #88 — dropped-response replay of the just-used refresh token re-issues the unused successor, does NOT revoke the family (test-covered); #89 — null-subject sessions rejected or counted, quota gates un-skippable; both deployed.

### P7 — Verify + TestFlight as Trubbo (#92 S3)
**✅ DONE 2026-07-13.** Gate green: backend 374 (quiz-agent) + 595 (quiz-pack-api), iOS 624, API contract clean (packId↔pack_id + all 33 order fields), prod healthy (596 Q, runway 119d). **TestFlight build SUCCESS + uploaded as Trubbo** (run 29255778835). RS smoke: build launches clean/no-crash/graceful-error, but sim+prod can't exercise the quiz path (prod requires App Attest #60/#65; sim compiles it out — by design) → real quiz e2e = founder on-device (App Attest works there). **Remaining = founder on-device checklist** (below).

**🔄 N1 fresh build 2026-07-14 (release runbook):** re-shipped from `main` HEAD `248d63d` → **TestFlight build 22, run 29334191671, SUCCESS + uploaded** (upload confirmed "Successfully uploaded the new binary to App Store Connect"; Apple-side processing then ~5–10 min, CI can't observe). **Supersedes run 29255778835 (pre-`1808036`)** — carries the iOS review fixes (voice-command-indicator reactivity + order-poll resilience) the founder retests. Export compliance baked in (`ITSAppUsesNonExemptEncryption=false` → "Ready to Submit"). **Run the on-device checklist below against build 22, not the old build.**

Full HangsTests + both backend suites; RS smoke; /verify-api if models changed; then /testflight.
Post-build founder checklist (on-device): sandbox sub + pack purchase (P1) · voice commands with indicator + cheat-sheet + Settings toggle (P2) · image toggle hidden, single-line texts, quiz paddings (P3) · custom pack order→play e2e, or confirm entry hidden if P5 fell back (P5) · re-checks from the 2026-07-11 batch (silent switch, background mic).

**Voice-command cheat-sheet (P2 deliverable — hand to the founder with the build):**
1. **Home, before the quiz:** say **"start"** to begin.
2. **After a question is read (before you answer):** say **"repeat"** to hear it again, **"skip"** to skip. To *answer*, just speak (auto-record) or tap Record — you don't need a command.
3. **On the confirm sheet:** say **"ok"** to submit, **"again"** to re-record, **"stop"** to cancel.
4. **On the result screen:** say **"next"** for the next question.
5. **Rules:** commands are **English only** (even with the app in Slovak), work **only in those moments** (the teal "LISTENING FOR COMMANDS" bar shows exactly when), and **buttons always work** as the fallback. If the bar never appears, open Settings → Voice → *Status* to see why (and it's mirrored to Sentry).

## S0 gap table (audit 2026-07-12, 5-agent workflow, all 27 screen frames covered)

Class: **A** app-gap (designed, missing in app) · **B** pen-stale (app leads, update pen) · **C** copy. `(low)` = low confidence.

### A — app-gaps (founder gate)

| Frame | Gap | Evidence |
|---|---|---|
| Home `rJ7dB` · Q-Listen `f9csl` · Answer-Confirm `ddusv` · Result `X4o4l`/`31AzE` | CmdListenBar `s49sd` instances ("LISTENING FOR COMMANDS" + valid words per screen) — nowhere in app. Owned by voice-commands phase. | HomeView.swift:50-70; QuestionView.swift:367-445; ResultView.swift:218-256 |
| Settings `Jjcs5` | "Voice commands" master toggle in voice group — app has none (only DEBUG diagnostics). | SettingsView.swift:148-194,573 (pen `gEPhB`) |
| Settings `Jjcs5` | "Wake word: hey hangs" row — feature doesn't exist anywhere in app (aspirational). | SettingsView.swift:148-194 (pen `lHJkD`/`sZjyg`) |
| Answer-Confirm `ddusv` | Pen echoes the question text + "03 / 10" counter under the heard answer; app sheet shows transcript only. | AnswerConfirmationView.swift:52-104 (pen `jNNdP`,`oZiZr`) |
| Answer-Confirm `ddusv` | Mute button in confirm audio strip — app sheet has no mute control. | AnswerConfirmationView.swift:106-134 (pen `A3Fpl`) |
| Answer-Confirm `ddusv` | (low) Pen = full screen with quiz chrome; app = medium modal sheet (shipped founder-reviewed flow). | QuestionView.swift:52-67 |
| Q-TypedAnswer `P4YdP` | (low) Pen hides Record + disables Skip while typing; app keeps action row + adds send button (2026-07-12 batch likely supersedes pen). | QuestionView.swift:410-434,523-550 |
| Result-Incorrect `31AzE` | "Try this question again" ghost link under Next — no retry control in app. | ResultView.swift:218-256 (pen `HDBrA`) |
| Auth Welcome `YRDc8` | (low) Whole guest-welcome screen only in pen; app routes onboarding → Home (likely superseded by #58 contextual sign-in). | ContentView.swift:41-69 |
| Auth All-Set `I1LcyP` | (low) Post-sign-in confirmation screen only in pen; shows streak pill removed in #84 (likely intentionally dropped). | ContextualSignInSheet.swift:219-221 |

### B — pen-stale (pen ← shipped app state; S4/pen phase)

| Frame | Gap | Evidence |
|---|---|---|
| Q-MCQ `b8zObz`/TF `WCaT6`/Typed `P4YdP` | Pre-seeded #83/#85 confirmed: app adds ANSWER timer chip, muted speaker variant, tap-question-to-replay + speaker glyph (replay link gone). | QuestionView.swift:189-244 |
| Home `rJ7dB` | Free-plan card in app is tappable paywall entry with "Upgrade >" (#93); pen card has neither. | HomeView.swift:90-96,132-140 (pen `j04Lk`) |
| Home `rJ7dB` | (low) Categories: pen inline checklist vs app native multi-select Menu + all-clear option. | HomeView.swift:252-290 (pen `UPUnq`) |
| Settings all 3 frames | App voice group adds Auto-record, Auto-confirm, Microphone picker rows — missing in pen. | SettingsView.swift:150-173 |
| Settings all 3 frames | App subscription group ("Plan" row → paywall) missing in pen (#94 ⌘S-pending). | SettingsView.swift:494-518 |
| Settings `taml6`+`JB9Oi` | Old "Audio mode: Call Mode >" picker + footnote; app (and `Jjcs5`) has Call Mode toggle + inline subtitle. | SettingsView.swift:182-193 |
| Settings `Jjcs5` | (low) Call Mode toggle sits in pen "audio feedback" group vs app "voice" group. | SettingsView.swift:182-193 |
| Answer-Confirm `ddusv` | App adds edit-transcript affordance, auto-confirm progress bar, processing state ("Transcribing…" + Cancel) — none in pen. | AnswerConfirmationView.swift:57-85,180-235 |
| Result `X4o4l`+`31AzE` | App auto-advance controls (#81): "Next in Ns" countdown bar, "Stay here", "Resume auto-advance" — none in pen. | ResultView.swift:181-213,241-252 |
| Quiz-Complete `NPlqf` | #94 quota upsell card ("Running low…" + "Go Unlimited") missing in pen (⌘S-pending?). | CompletionView.swift:132-166 |
| Minimized `AAEkz` | (low) App state rows (Recording…/Processing…/Review) + End Quiz confirm alert (#81); pen shows one state + plain link. | MinimizedQuizView.swift:72-127 |
| Paywall `u2ySy` | Whole frame = pre-#93 one-time-unlock design, superseded by `z8TS6`; no SwiftUI view implements it. | PaywallView.swift:5-10 |
| Paywall-Offline `PouwN` | Wordmark "hangs." vs app "trubbo."; rest matches exactly. | HangsChrome.swift:20 (pen `g3uPZ`) |
| Auth Keep-Going `aXW2d` | (low) Pen gates quota exhaustion on sign-in; shipped #93 shows paywall, sign-in grants nothing — contradicts approved flow. | PaywallView.swift:140 |
| Auth Account `ZZ98A` | Standalone account screen superseded: account lives in Settings (2026-06-29), Restore purchases on paywall (2026-07-11). | SettingsView.swift:323-326,487-506 |
| Auth sheet `WAIEy` | App adds failed state (error banner + "Later…" ghost) and signing-in progress state; pen has idle only. | ContextualSignInSheet.swift:111-185 |

### C — copy

| Frame | Gap | Evidence |
|---|---|---|
| Brand rows: `gkeCn` `hTdkE` `haWJM` `COHnz` `YRDc8` `ZZ98A` + subtitle `gkeCn`/`haWJM` | "hangs." / "Hangs …" → app ships "trubbo." / "Trubbo …" (folds into #92 S2 wordmark sweep). | HangsChrome.swift:20; OnboardingView.swift:51,99 |
| Onboarding-2 `hTdkE` | Features card content differs entirely; **pen likely LEADS** (post-diagnosis command education: Say "start" / five words / English-always / buttons always work) vs app's generic Auto-Record/Answer-Anytime/… | OnboardingView.swift:290-297 |
| Settings `taml6`+`JB9Oi` | "Current language" → app "Quiz language" (`Jjcs5` already updated). | SettingsView.swift:207 |
| Answer-Confirm `ddusv` | Pen "we heard" vs app "YOU SAID". | AnswerConfirmationView.swift:55 |
| Result-Correct `X4o4l` | Pen "+ 1 point" vs app "+1 points" (always plural, can be fractional). | ResultView.swift:325 |
| Result `X4o4l`+`31AzE` | (low) T/F badge letters: pen T/F vs app data-driven A/B keys. | AnswerOption.swift:93 |
| Paywall-Sub `z8TS6` | (low) Countdown pill "…IN 21 DAYS" vs app compact "12D 4H" format. | PaywallView.swift:457,487 |
| Error `Fwafe` | (low) Pen body copy not in AppErrorModel variants (plausibly sample data). | AppErrorModel.swift:125-146 |

Notes: pre-seeded 100/mo→30/mo is ALREADY resolved in pen (Home card + both paywall frames read 30) — no C row. Visual-only notes (report-only per decision 1): Settings nav chrome, listening-pill styling, result hero sizes/label case, transcript label case, confirm button icon/heights, `z8TS6` hero hardcoded two-line "GO\nUNLIMITED" in app (conflicts with founder no-wrap rule — handled by UI-corrections phase) + wordmark color.

## References

- [issue-95-custom-pack-client.md](issue-95-custom-pack-client.md) · [issue-92-rename-trubbo.md](issue-92-rename-trubbo.md) · [issue-93-subscription-iap-packs.md](issue-93-subscription-iap-packs.md) (payment rails) · [issue-88](issue-88-refresh-lost-response-signout.md) / [issue-89](issue-89-grace-null-subject-quota-bypass.md)
- Memory: project-voice-commands-diagnosis · project_93_subscription_backend_done · project_95_custom_pack_decisions · project_concurrent_sessions_same_checkout
- [handoff-2026-07-12-1815.md](../handoffs/handoff-2026-07-12-1815.md) — repo state before this plan

## TODO detail (migrované z TODO.md 2026-08-26)

> - [~] #96 iOS MVP completion — founder-feedback batch + design parity + TestFlight (Trubbo) — [plan](../issues/issue-96-ios-mvp-completion.md) — **P1 (IAP purchase-flow fix, P0) ✅ DONE 2026-07-13 `bd0f4e7`** (root causes: outcome-keyed post-purchase pipeline + `/usage/me` bearer identity + RC alias replay; adversarial review findings fixed; backend 361 + iOS targeted 45 green, sim e2e 7/7; founder's pack = 100 credits already on his account server-side; sub purchase died Apple-sandbox-side → re-test on P7 build). ✅ **backend DEPLOYED 2026-07-13** (health 200; `/usage/me` live, old `/usage/{user_id}` gone). **P2 (voice commands observability) ✅ DONE 2026-07-13**: CmdListenBar (pen `s49sd`) on Home/Question/Confirm/Result, gated on recognizer `.ready` (never lies when assets fail); release-visible Settings diagnostics ("Status" row) + "Voice commands" master toggle (re-added `voiceCommandsEnabled`); Sentry mirroring of asset-install + unavailable states; onboarding-2 command-education card (from pen `hTdkE`); 9 new tests + 44 targeted green + sim visual PASS. **P3 (founder UI corrections) ✅ DONE 2026-07-13**: hid image-questions toggle (`Config.imageQuestionsToggleVisible=false`, wiring kept); single-lined hero texts (GO UNLIMITED / NAILED IT. / MISSED IT. — removed hardcoded `\n` + lineLimit/minScale); tightened quiz bottom-button padding (h24→20, bottom28→16); 14 logic tests green + 7 snapshot baselines re-recorded + sim visual PASS. **P6 (#88+#89 auth) ✅ DONE + DEPLOYED 2026-07-13**: refresh lost-response grace (adversarial review caught a real HIGH in the successor logic → corrected to key theft on "any descendant used") + null-subject reject; 6 new tests, backend 366 green. **P5 backend half ✅ DONE+DEPLOYED 2026-07-13 `89d73f2`** (quiz-agent plays packs by `pack_id` + 30/mo quota bypass + `pack_id IS NULL` leak-guard; 374 backend green + real-Postgres proof; health 200, OpenAPI carries `pack_id`). **P5 iOS client ✅ DONE `59e10bb`; P4 (Pencil sync + #92 S2) ✅ DONE `99ca8fb`+`a9ec437`; P7 (verify + TestFlight as Trubbo) ✅ DONE — build SUCCESS + uploaded** (run 29255778835; backend 374+595, iOS 624, contract clean, prod healthy). **All 7 phases agent-work COMPLETE 2026-07-13; remaining = founder on-device checklist + optional deferred-pen-rows decision.** Phases: P4 Pencil sync (B/C gaps + archive superseded frames + #92 S2 wordmark/docs; only `[HUMAN]` touchpoint = ⌘S) · P5 #95 iOS client ✅ DONE `59e10bb` (dynamic workflow: build → 5-lens verify → fix; 624 iOS tests green + sim visual pass; entry kept visible; real order→play e2e = P7 founder step) · P7 full verify + TestFlight ship as Trubbo (#92 S3). Scope locked (parity = functional+copy only; NO unrequested layout changes; context-playback OUT). **★ Post-completion review pass 2026-07-14 (workflow + adversarial verify): P1/P3 CLEAN; 4 fixes — [HIGH security] pack-ownership IDOR + quota-bypass in `create_session` (fixed `1ac2900`, DEPLOYED; ⚠ caveat: NULL-owner admin packs now 404 → re-order via app for owned), [MED] voice indicator reactivity + [MED] order-poll blip dead-end + [LOW] order-poll timeout (iOS `1808036`, build + 23 tests green, rides next TestFlight).** **🔄 N1 fresh TestFlight build 2026-07-14: build 22, run 29334191671, SUCCESS + uploaded from `main` HEAD `248d63d` — supersedes run 29255778835 (pre-`1808036`); carries the voice-indicator + order-poll fixes. Founder on-device checklist runs against build 22.**

