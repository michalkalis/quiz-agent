# Trubbo visual style

**Status: DRAFT, waiting for founder approval (#254 — design that does not look AI generated, 2026-12-02).** Until approved, rules 1 to 24 describe what is already decided and built, except rule 15, which is a proposal; rules 25 to 33 and the open points at the end are proposals too.

The visual twin of `copy-style.md`. Read it before any work that changes how the website (`apps/website`), promo (`apps/social-studio`, App Store pictures) or the app looks. It records decisions; it does not replace the tokens. Tokens live in code: `Theme.swift` (app), `template.html` (website), `theme.ts` (promo).

## Principles (founder)

1. **Content first, calm.** Simpler beats decorative. Design never takes space from content. (2026-10-08)
2. **One hand.** Web, promo and app look like one product made by one person: same colours, same pictures, same mascot.
3. **Native over custom in the app.** System bars, sheets, gestures and Liquid Glass stay stock; glass only on controls, never on content. (2026-07-06, 2026-09-14)
4. **Show the real thing.** Real screens, real questions, real voice. No mock data that the product cannot produce.
5. **Variants first.** A visible change goes: preview or variants, founder pick, then code. (2026-07-28)

## Colour

6. **Flat colour is the default.** Category cards, buttons and page backgrounds are solid fills.
7. **Ink is the action.** The main button is ink (near black), inverted in dark. Colour is for content: categories, the chosen option, status.
8. **One colour per category, flat fill.** Cobalt, mandarin, mint, rose, yellow, violet, lime; text on it is ink or white by contrast, never a tint.
9. **Status colours are reserved.** Green = listening for commands, pink = open mic for an answer, amber = warning. Red is for failures, not for a wrong answer.
10. **Outlines, not shadows.** Hairline borders replace drop shadows. One lifted element per screen at most (main action or the question card).
11. **Every text and background pair meets WCAG AA** (4.5:1 body, 3:1 large). Dark mode uses the deeper fills.

## Type

12. **App:** content (questions, answers, scores) in Rethink Sans; controls in the system font so they follow Dynamic Type. Ukrainian content in Manrope.
13. **Website:** headings in Calistoga, body in Funnel Sans, the wordmark in Rethink Sans ExtraBold.
14. **Promo:** Rethink Sans.
15. **Never a default font** (proposed; the game, invite and 404 pages do not follow it yet, see step 254.4 — stránky hry, pozvánky a 404). No system font stack, Inter, Roboto or Arial on a public page or picture.
16. **Display text stays on one line** and scales down instead of wrapping. No "…" in buttons. (2026-07-12)
17. **Sentence case.** No all-caps headlines; small uppercase labels only where the app already uses them.

## Shape and layout

18. **Round, generous corners** from the tokens: cards 24 to 32, pill buttons. Inner corners follow the outer one (16 inside 24).
19. **Tap targets at least 44 pt / px.**
20. **Tilted colour cards are the brand motif** (hero deck, share pictures). Use it sparingly; one deck per view.

## Pictures

21. **Own drawings only.** Two-colour print look: one accent shape plus navy overprint, slightly off register, rounded forms, round line ends. Recipe and sources in `docs/design/illustrations/start-setup/`. (2026-12-01)
22. **No Apple system icons as pictures, no emoji, no emoji sets, no stock or generated images.** System icons stay only for standard controls in the app. (2026-12-01)
23. **The mascot** is the one from `apps/website/src/mascot.svg`; it blinks and glances, nothing more.

## Motion

24. **Motion only where it carries meaning** (listening, countdown, card change, a word being spoken). No looping decoration. Everything stops under reduced motion. (2026-10-08)

## Proposed: never (the tell-tale signs of generated design)

Each is a finding in review. Source: research `docs/research/design-bez-ai-vzhladu-2026-12-02.md`.

25. Colour gradients on backgrounds or text; glowing accents; blurred colour blobs. (Still present on the share card and in the app demo video until steps 254.13 — zdieľaná karta and 254.8 — ukážkové video land.)
26. Glass or blur on content surfaces on the website and in promo (the app already follows principle 3).
27. A grid of identical cards made of icon, heading and text. Show steps with pictures or with the real screen.
28. A badge or small label above the headline as decoration.
29. Cards inside cards.
30. Pulsing dots, auto-scrolling strips, scroll effects, strong elastic easing.
31. Fake hand-made texture (paper, grain or scan filters) with nothing real behind it.
32. Phone frames around every screen; use a frame only when the picture must read as "this is the app".

## Proposed: how a visual change is checked

33. **Look at it before it ships.** Render the result (browser for web at 390 and 1280 wide, light and dark; simulator for the app; a still for promo), compare with these rules, fix the differences, at most four rounds. A PR that changes a look carries a before and after picture.

## Open points for the founder

- **Heading font:** the website uses Calistoga, the app and promo use Rethink Sans. Keep the difference or unify.
- **Category colours in promo** differ from the app for four categories (entertainment, movies and music, food, sports).
- **Three slightly different pinks** across app, website and promo.
- **`hangs-redesign-spec.md` is out of date** (cream, Anton, pink button); move to the archive.
