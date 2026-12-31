# Trubbo visual style

**Status: approved by the founder on 2026-12-02 (#254 — design that does not look AI generated).** Rules 1 to 24, 33, 34 and 35 are binding. Rules 25 to 32 are defaults, not bans: the founder asked not to take that list strictly.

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
8. **One colour per category, flat fill, the same in the app and in promo** (founder, 2026-12-02; the app's mapping in `Theme.swift` leads). Cobalt, mandarin, mint, rose, yellow, violet, lime; text on it is ink or white by contrast, never a tint.
9. **Status colours are reserved.** Green = listening for commands, pink = open mic for an answer, amber = warning. Red is for failures, not for a wrong answer.
10. **Outlines, not shadows.** Hairline borders replace drop shadows. One lifted element per screen at most (main action or the question card).
11. **Every text and background pair meets WCAG AA** (4.5:1 body, 3:1 large). Dark mode uses the deeper fills.

## Type

12. **App:** content (questions, answers, scores) in Rethink Sans; controls in the system font so they follow Dynamic Type. Ukrainian content in Manrope.
13. **Website:** headings in Calistoga, body in Funnel Sans, the wordmark in Rethink Sans ExtraBold. The website heading font differs from the app and promo on purpose (founder, 2026-12-02).
14. **Promo:** Rethink Sans.
15. **Never a default font.** No system font stack, Inter, Roboto or Arial on a public page or picture.
16. **Display text stays on one line** and scales down instead of wrapping. No "…" in buttons. (2026-07-12)
17. **Sentence case.** No all-caps headlines; small uppercase labels only where the app already uses them.

## Shape and layout

18. **Round, generous corners** from the tokens: cards 24 to 32, pill buttons. Inner corners follow the outer one (16 inside 24).
19. **Tap targets at least 44 pt / px.**
20. **Tilted colour cards are the brand motif** (hero deck, share pictures). Use it sparingly; one deck per view.

## Pictures

21. **Own drawings only.** Two-colour print look: one accent shape plus navy overprint, slightly off register, rounded forms, round line ends. Recipe and sources in `docs/design/illustrations/start-setup/`. (2026-12-01)
22. **No Apple system icons as pictures, no emoji, no emoji sets, no stock or generated images.** System icons stay only for standard controls in the app. (2026-12-01) One exception: an emoji puzzle (#269), where the emoji are the question itself (founder, 2026-12-30); drawn from Noto Color Emoji, never from Apple's set.
23. **The mascot** is the one from `apps/website/src/mascot.svg`; it blinks and glances, nothing more. It stays on carousel covers; house drawings do not replace it (founder, 2026-12-02).
    - **23a. Centre drawings by visual weight, not by their box.** A drawing with a heavy shape on one side and thin lines on the other sits off balance when its box is centred; shift it toward the light side (founder, 2026-12-02).

## Motion

24. **Motion only where it carries meaning** (listening, countdown, card change, a word being spoken). No looping decoration. Everything stops under reduced motion. (2026-10-08)

## Voice buttons (exception to rules 6, 24, 25 and 30)

35. **A voice button may blend colour and move with the voice** (founder, 2026-12-08, #257 — Home as game setup and living voice buttons). A button the app is listening for shows a soft pastel orb under its word, and light running along the word; the orb follows the voice level. The button does not fill while the word is still being recognised (founder, 2026-12-14, #263 — beta feedback); a recognised command shows as a short mint flash. Limits: it all stays inside the button shape and nothing glows around it; the word stays readable (4.5:1 on the button body); each button has one subtle hue (answer green, next blue, repeat purple; pink stays for recording the answer); it moves only while the app listens, and stands still under reduced motion. The main button is ink in light mode and light in dark mode; the secondary is white with no outline, light grey on a white card. Nothing else gets this: no decorative blends, no pulsing elsewhere.

## Captions in promo videos

34. **One caption style** (founder, 2026-12-02). What Trubbo or the narrator says sits as large, bold Rethink Sans in one band above the screen, centred, at most three lines, straight on the flat category colour with no box behind it. Its colour is the category's text colour: white on cobalt, rose and violet, ink on mandarin, mint, yellow and lime. Words appear as they are spoken; in the karaoke form the whole line is there from the start, faint, and each word turns solid when spoken. One spoken line on screen at a time. What the player says is a white pill bubble with ink text near the bottom of the frame. No emoji, icons, outlines or gradients in captions; solid caption text meets 4.5:1 on every category colour, faint karaoke words at least 3:1.

## Sound reels on social media (exception to rules 14, 16 and 22)

36. **The "guess the sound" reels use one flat red (`#FF4E2A`), one real photo and one large text in Archivo condensed** (founder, 2026-12-29, #210 — social marketing). Photos are public domain, CC0 or under the Pexels licence (editing and commercial use allowed), with author and source in `apps/social-studio/sounds/photos.json`. The video opens with "Guess the sound" over the thing the sound comes out of (a loudspeaker or a gramophone, cut out in colour); what made the sound appears only with the answer. The question is asked plainly, with no hints or jokes around it.

## Avoid by default (the tell-tale signs of generated design)

Not strict (founder, 2026-12-02): avoid these unless one clearly serves the content, and say why in the PR. Review mentions them in its summary, not as blocking findings. Source: research `docs/research/design-bez-ai-vzhladu-2026-12-02.md`.

25. Colour gradients on backgrounds or text; glowing accents; blurred colour blobs.
26. Glass or blur on content surfaces on the website and in promo (the app already follows principle 3).
27. A grid of identical cards made of icon, heading and text. Show steps with pictures or with the real screen.
28. A badge or small label above the headline as decoration.
29. Cards inside cards.
30. Pulsing dots, auto-scrolling strips, scroll effects, strong elastic easing.
31. Fake hand-made texture (paper, grain or scan filters) with nothing real behind it.
32. Phone frames around every screen; use a frame only when the picture must read as "this is the app". Promo videos of the app keep the phone frame throughout (founder, 2026-12-02).

## How a visual change is checked

33. **Look at it before it ships.** Render the result (browser for web at 390 and 1280 wide, light and dark; simulator for the app; a still for promo), compare with these rules, fix the differences, at most four rounds. A PR that changes a look carries a before and after picture.

## Open points for the founder

- **Three slightly different pinks** across app, website and promo.
- **`hangs-redesign-spec.md` is out of date** (cream, Anton, pink button); move to the archive.
