# Trubbo: design and copy principles

The entry point for anything a player sees, reads or hears. This page says how we decide. The detailed rules live in the documents below and win over this page when they are more specific.

| You are changing | Read first |
|---|---|
| Look of the app, website or promo | [`design/visual-style.md`](design/visual-style.md) |
| Any text, spoken line, store text or post | [`design/copy-style.md`](design/copy-style.md), checked in CI by the copy review job |
| A screen in the iOS app | `.claude/rules/ios-components.md` (which shared component to use) and `Theme.swift` (all tokens) |
| Illustrations | the existing sets in [`design/illustrations/`](design/illustrations/) |
| The website | [`apps/website/README.md`](../apps/website/README.md) |
| The design catalog (every token, component and screen, generated from the code) | `scripts/design_catalog/` and the `/design-sync` skill |

The code is the source of truth for colours, type and components. The catalog mirrors it. [`design/hangs-redesign-spec.md`](design/hangs-redesign-spec.md) and the dated decision files describe earlier versions: use them for background only.

## How we decide

- **Variants first, code second.** A visible change goes: a few finished variants, the founder picks, then code. Why: a picture settles in a minute what a description cannot.
- **Finished quality, not placeholders.** Show variants with real questions and real states. Show motion as a working animation with real input. Why: a rough sketch of an animation says nothing about how it feels.
- **Judge the whole screen, not the changed part.** Never improve one element and make its neighbours worse.
- **Look at the result before you ship it.** Render it in light and dark, on the smallest supported phone and with larger text. Web pages at 390 and 1280 points. Put a before and after picture in the pull request.
- **Leave alone what was tuned with testers.** The multiple choice layout, the one line headline, the answer area and the confirmation sheet took many rounds. The list is in [`design/redesign-194-critical-spots.md`](design/redesign-194-critical-spots.md); check it before you move anything there.

## How it looks

- **Content first, calm.** The question gets the space. Decoration never takes it. Why: people glance at the screen while they talk.
- **One hand.** App, website, store pictures and videos look like one product made by one person: same colours, same pictures, same mascot.
- **Native over custom.** System bars, sheets, gestures and the back swipe stay standard. Why: they are familiar, accessible and survive the next iOS.
- **Show the real thing.** Real screens, real questions, the real voice. Never a mock of something the app cannot do.
- **Flat colour, outlines, few effects.** Colour belongs to content and categories, the main action is ink, status colours keep one meaning each.
- **One family of pictures.** Our own rounded two colour illustrations. No emoji, stock pictures or generic system icons where a picture should tell a story. The one exception is an emoji puzzle, where the emoji are the question itself (founder, 2026-12-30, #269 — emoji puzzles).
- **An option deserves a picture that explains it.** Text comes second and stays at a few words.
- **Big text stays on one line** and shrinks before it wraps. Buttons never end in "…".
- **Avoid the generated look:** gradients everywhere, glowing cards, three identical boxes in a row. A guide to taste, not a ban list.
- **No special look for the kids section.** The parent plays, so the normal screens apply.
- **The mascot and the logo stay as they are** until the founder picks a change. An experiment on social media does not change the app or the website.

## How it moves

- **Motion only when it means something:** listening, time running, a card giving way to the next one. No decorative loops.
- **Voice buttons are the exception.** The orb inside the button reacts to the voice, each button keeps its own hue, and the button does not fill up while a word is being recognised.
- **Everything stands still under Reduce Motion** and still makes sense.

## Everyone can use it

- **Contrast meets WCAG AA** and text is never cut off at larger sizes.
- **Every control has a screen reader label and a comfortable tap area.** Why: people tap with the phone in a holder, in a hurry or in the dark.
- **Colour is never the only signal.** Right and wrong also differ in shape or text.
- **Every sound has something visible beside it,** because the quiz must work on mute.

## How it speaks

- **First ask whether the text is needed.** No filler subtitles, no sentence that repeats the heading.
- **It sounds like a person.** The test: would a friend say this out loud? No office nouns, no marketing words, no "not X but Y", no three adjectives in a row.
- **Informal and to one person.** Singular address in Slovak, Czech and Ukrainian, gender neutral. Buttons use the imperative. Only legal texts are formal.
- **No dashes as punctuation.** Use a comma, a colon or a new sentence. Why: they are the clearest sign of machine written text.
- **Write in each language, do not translate word by word.** Check every language in the same change. Slovak uses "ťuknúť" for a tap, never "klepnúť".
- **Say what to do next.** An error names the problem in plain words and offers a way out. Never an endless spinner, never a code.
- **Explain less.** If a screen needs a paragraph, change the screen.
- **The name is Trubbo.** The code name in folders and targets never reaches a player. One run is a quiz ("kvíz"), not a session.
- **Look at new text on its real screen** before you call it done, in the longest language.

## Bad conditions are part of the design

A screen is finished when it also works with a slow answer, no connection, a refused microphone and an empty list. The player always sees progress or a clear error with a way out.
