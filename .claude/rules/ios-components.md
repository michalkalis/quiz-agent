---
paths:
  - "apps/ios-app/**/*.swift"
---

# Shared Components (Trubbo iOS) — which one to use

Inventory of `Views/Components` (#188 — unified design system, track C). Reuse before inventing: a new
screen composes these; a genuinely new shared component gets a row here and a
sample in `HangsTests/ComponentSamples+*.swift` (pixel snapshots per state, the
images the design catalog is built from). Tokens: `Utilities/Theme.swift` only.

## Actions

| Component | Use for |
|---|---|
| `HangsPrimaryButton` | The one main action of a screen (start, next, buy). States: disabled, `isLoading`/`showsSpinner` (`loadingStyle: .spinnerOnly` under a status surface that already names the wait), countdown fill (auto-advance). Title: one line at default size, two at larger text, never "…" (`singleLineTitle`: always one line, for a two-button row). One per screen. |
| `HangsSecondaryButton` | A secondary full-width action under the primary (settings, maybe later), or the equal-width twin beside it (answer sheet: Again next to Confirm, #208.6). |
| `HangsGhostButton` | Low-emphasis text action (restore purchases, "not now"). |
| `QuestionSkipButton` | Skipping the current question; has its own skipping/disabled states. |
| `HangsNavChip`, `HangsNavChipLabel` | Square icon chip in a top bar (close, back); the label alone, for a chip that is a `Menu` or `NavigationLink`. |
| `PlaySoundButton` | The clip of a sound question on its own (#267). `look: .card` = ink pill with white text right above the question text on its card, `.quiet` = plain text on the result; `phase:` idle, loading (spinner, not sampled), playing. |
| `HangsSourceLink` | Tappable source domain under an answer. |
| `LivingVoiceButton` | The voice button: a pill whose coloured orb moves with the mic level. States: idle, listening, recognized (a mint flood of at most 250 ms when the command matched; no fill while the word is still being recognised), disabled, busy (`busyLabel:` set, #263: a spinner replaces the word, the word stays in the layout unseen so the size is unchanged, taps do nothing; used while an answer is graded or a skip loads, on Answer, or on Next in a silent quiz). It carries no time: the answer time is the line on the question card. `role:` primary (the answer, Start) or secondary (Next, Repeat); `hue:` its tint (green, blue, violet, pink); `onCard: true` on a white card. Used on Home (Start), the question screen, the answer confirmation sheet (Again + Confirm; on the no-answer sheet Again + Next below and a small Repeat question under the "Nothing heard" heading; the Repeat and the MCQ Answer button use the same one-Text mic label), the round-end screens (`RoundCompleteView` and `DailyRoundEndView`: Next quiz, Home) and `ErrorView` (Try Again). A spoken command is live only while its button is on screen (`QuizViewModel.offersCommand`). While live (listening or recognized) the label gets a leading `mic.fill` and the word in quotes (catalog key "Spoken word: %@"; one line, shrinks to 0.5, tighter padding); idle or disabled is plain. The mic and the word are ONE `Text` run (the icon inline), so the running light crosses both; `spokenTitle:` is the word the player really says when it is shorter than the title (Next quiz → "Next", sk Ďalší, cs Další, uk Далі) and shows only while live; VoiceOver keeps the full title. The round-end screens lay Next quiz (or Send to a friend) and Home side by side (`RoundEndButtonRow`, founder 2026-12-11). `showsSpeakingCue: false` for a status word that is not a command ("Listening…"). The result screen's Next stays a `HangsPrimaryButton`: it carries the auto-advance countdown. Snapshots are frozen with `forceStill`; the moving orb has no snapshot. |
| `ListeningAnswerButton` | The answer recording surface while the mic is open (founder 2026-12-10): ONE full-width pill in the answer-mic pink (`listenStrong`) with a stop glyph, the "Listening…" word and bars that follow the real input level (`LevelHistory`, newest on the right; Reduce Motion or `forceStill`: static bars). Tap ends the recording; VoiceOver name stays "Listening…". It owns the whole button row: the owner (`QuestionVoiceFooter`, MCQ `mcqSkipChip`; both draw the Answer button through `QuestionAnswerButton`, MCQ without Type and not while the mic is closed for answers) does not draw Next, Type or Answer meanwhile, and shows no strip between card and buttons (the 4 pt `GlowSweepLine` slot stays, invisible, and the open-mic hint line is not shown): the card and the row do not move. `hint:` (didn't catch / spelling, founder 2026-12-11) replaces the word "Listening…" inside the bar with the note's existing text (`QuestionVoiceNote.text`), same bar size; VoiceOver name = hint + ". Listening…". Snapshots only still (`listeningAnswerButton.recording`, `.recordingHint`). |
| `QuizControlPill` | Quiz-screen mute + pause pair (toolbar glass); pause alone in a silent quiz (`onMute: nil`). |
| `.quizToolbar(…)` | The one quiz top bar (✕, mute + pause, ⋯) on the question AND result screens. Quiz screens also cap Dynamic Type at `QuizTypeSize.screenCap`. |
| `QuizOverflowMenu` | Quiz "…" menu (settings, feedback, rate question). |

## Layout and rows

| Component | Use for |
|---|---|
| `HangsHeroBlock` | Big display title (+ subtitle) at the top of a screen. Any other display headline uses `.hangsHeadlineFit()` (one line, scales down). |
| `HangsSectionLabel` | Uppercase caption label above a group, one colour app-wide (`sectionLabel`); a colour argument only for a verdict label. |
| `HangsCard` | Any grouped surface; don't hand-roll a rounded rectangle. |
| `HangsConfigRow` | Settings row with a value (and chevron when it opens something). Value in `rowValue`; it moves under the title when both don't fit one line. |
| `HangsConfigRowLabel` | The same row without a button, as a `Menu` label (Home pickers). |
| `HangsToggleRow` | Settings on/off row. |
| `HangsValueRow` | Read-only label + mono value (build info, stats). |
| `HangsDivider` | Hairline between rows. |
| `LargeTextStack` | A sentence beside a short action (retry row, Plus card): `HStack` at every ordinary text size, stacked at the accessibility sizes so words don't break. |
| `HangsBrandMark`, `TrubboMark` | The brand mark: mascot head + "trubbo" wordmark (centre of Home's top bar between the Profile and Settings buttons, recap and ranking share images); `TrubboMark` is the head alone. |
| `HangsTopBar` | Logo-less top row for every other screen (end of round, paywall): its controls on the trailing side at the brand row's height (#198). |

## Quiz

| Component | Use for |
|---|---|
| `HangsQuizProgressHeader`, `HangsSegmentedProgress`, `HangsProgressBar` | Quiz top chrome under `.quizToolbar`: category + counter + segmented progress (one segment per question, recording tint); the thin bar is its long-set fallback and the Profile stat tiles' bar. |
| `HangsQuestionPrompt` | The question text with its accent bar; scales down, never wraps off screen. |
| `HangsDeckCard` | #194: the opaque category-colour card a question sits on (category chip + optional accessory); glass stays on the controls around it. `isCalm: true` (#224) = neutral surface with a category dot and name: the solo result. |
| `HangsCategoryChip` | The category name in capitals as plain text, on a deck card's header (founder 2026-12-11: the white pill looked like a button beside Repeat). No fill, no side padding: it starts at the question text's edge, in the card style's ink; shrinks at large text. |
| `MCQOptionPicker` | Multiple-choice answers (picks `AnswerOption` rows or `AnswerTile` grid by option count/length); `reveal:` = the options read-only with the correct and chosen one marked (result question sheet). Don't use `AnswerOption`/`AnswerTile` directly. |
| `AnswerOption`, `AnswerTile` | One answer row / grid tile inside `MCQOptionPicker` (default, selected, correct, incorrect, loading). Building blocks only, never placed on a screen directly. |
| `QuestionListenBar` | Voice bar of the multiplayer room's answer controls only: state, countdown and "Processing…" in a reserved slot (`QuestionListenPhase.strip`). The solo quiz screen no longer has a voice bar (#257.2): it uses `LivingVoiceButton`, `QuestionVoiceNoteLine` and `QuestionCountdownLine` (on the card) instead; the Answer button's busy spinner shows grading and skipping. |
| `ListenBar` | No longer on any solo screen: the round-end screens and the error screen use living voice buttons (#257). Still what the multiplayer `QuestionListenBar` draws. The answer confirmation sheet no longer has one (#257: its Again button is a `LivingVoiceButton`; "didn't catch that" is a `QuestionVoiceNoteLine`). `heard:` shows "what the app hears" (the command the words resemble, with a fill toward its threshold). Home no longer has a command bar. |
| `QuestionVoiceNoteLine` | One quiet line under the solo question card (and above the buttons on the answer confirmation sheet) for what the player must know when voice does not work (commands off, mic or speech refused, "didn't catch that", spelling), with a Turn on / Open Settings control where one fixes it. |
| `QuestionCountdownLine` | The answer time as a thin line on the bottom edge of the solo question card (founder 2026-12-10, "time belongs to the question"): full at the start, drains right to left, seconds beside it, in the card's text colour; frozen when paused, steps once a second under Reduce Motion; one line for every solo mode. Sits in the `HangsDeckCard` content (QuestionView `answerTimeLine`). The multiplayer room keeps `QuestionListenBar`. |
| `AnswerSpellingHint` | "You can also spell your answer" tip after a rejected transcript (#208.6), on the answer sheet only. |
| `VoiceLimitNotice` | Once-a-month "free voice answers used up" line with a quiet Plus link (2026-11-21 free tier split). |
| `ReviewBadge`, `QuestionProvenanceRow` | TestFlight-only review/translation badge and the question's provenance row. |
| `AmbientGlowWash`, `GlowSweepLine` | Voice feedback glow (animated; no snapshot). |

## Home

| Component | Use for |
|---|---|
| `HomePlanCard` | The plan/quota card (free, credits, subscriber, grace, expired); shown in Profile, no longer on Home. |
| `PlanVoiceAnswersLine` | Voice answers left this month, inside the free plan card (Profile only). |
| `HomePacksSection`, `HomePackRow`, `HomeCreatePackRow` | The user's question packs on Home (owns `MyPacksViewModel`): a pack row with play and menu, and the "create a pack" row under them. |
| `HomeSetupTile` | Home game-setup tile (#257.3): a switch with a picture, title and one status line (Voice, Timed). On = ink ring, colour picture and check; off = greyed. Breathes until first touched. |
| `HomeSetupSection` | The game-setup block on Home: the Voice and Timed tiles, the answer-time row under them (also with Voice off + Timed on) and the category row. |
| `HomeStartRow` | Bottom row of Home: Start (wider) beside Multiplayer, with the nearby-game notice above; stacks at large text. |
| `HomeMultiplayerButton` | Quieter white pill beside Start that opens the game together (#257.8). |
| `HomeNearbyNotice` | One-line "A game is nearby" notice with a Join pill above the Home buttons; never shows the host's name. |
| `ExtraCategoryBadge` | "NEW" label (plus "until <date>") of a free rotating category, on the deck card and the Home picker tile. |
| `HomeAIDisclosure` | The AI services note and Privacy Policy link under Start until the player's first quiz or joined game records the consent. |

## Unused — don't build on these

No call sites outside previews and their own file (re-audited 2026-12-09): `HangsStatBox`,
`HangsVerdictCard`, `HangsAnswerComparisonCard`,
`HangsInlineBadge`, `HangsResultBanner`, `HangsAnswerSticker`, `HangsBrandRow`,
`HangsRecordingBar`, `HangsFooterBar`,
`HangsTerminalLabel`, `HangsSessionDot`. Candidates for removal; not in the catalog.
