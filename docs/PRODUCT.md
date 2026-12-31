# Trubbo: product principles

What Trubbo is and the founder's standing decisions about it. Read this before you propose, build or word anything a player will notice.

These are principles, not history. If a task contradicts one of them, say so and ask the founder. Product matters (scope, feature behaviour, prices, limits, wording of promises) are always decided with the founder.
Related: [`DESIGN.md`](DESIGN.md) for looks and copy, [`SECURITY.md`](SECURITY.md) for the threat model, [`CONTEXT.md`](../CONTEXT.md) for the glossary.

## What Trubbo is

- **A quiz you play by voice.** Trubbo reads the question aloud, you say the answer. Why: this is what other quiz apps do not do, so it has to work better than anything else in the app.
- **It has a voice, it is not a host.** No AI moderator, no live voice agent, no conversation mode. Why: chatter slows the quiz down and costs money on every turn.
- **Not only for the car.** Car, party, cottage, an evening with the family: all equal, always given as open examples. Why: naming one place makes everyone else think it is not for them.
- **Fun first, never "educational".** Players come to be entertained, not taught.
- **Simple beats complete.** Judge every proposal by "does this simplify what is there?". Few settings, good defaults, no new blocking screen before play. Why: each extra option slows down everyone who does not need it.
- **For adults who like trivia, alone or with friends, and for families where a parent holds the phone.** Not a school or company tool.
- **Slovak, Czech and English.** Ukrainian is in the beta only and stays hidden in the App Store until the founder says otherwise. The whole interface follows the quiz language.

## Voice

- **Commands are recognised on the phone, at once.** Never send a command through the server. Why: a command that takes a second feels broken.
- **Few commands, in the quiz language, and always the same words.** A command works only where its button is on screen or a spoken prompt has just named it. Change the word lists in all languages together.
- **The buttons always work.** Voice never becomes the only way, and the game is fully playable without sound. Why: noise, a refused microphone or a sleeping child must not end the quiz.
- **Never lose the start of an answer.** Recording begins the moment Trubbo says "answer now". Why: people start talking immediately.
- **What was heard is an ordinary answer.** The server does not judge whether it "looks like an answer". An uncertain transcript is shown for confirmation instead of being thrown away.
- **Silence means "still thinking".** The first silence returns to thinking, the second offers the choices and waits. Never record in a loop.
- **Short prompts, few sounds.** One word is enough ("Think", "Answer"). Signals that the microphone is open or a command was accepted must be clear, a little quieter than the voice. No sounds for waiting or processing.
- **Every spoken line uses the app's own voice,** never the system voice. Why: a second voice sounds like a fault.
- **Ask for the microphone only when the player turns voice on,** with our own explanation first.

## Playing

- **Your answer is the headline of the result,** the correct answer comes right after it, then a short explanation and the source, in every mode. Why: the player wants to know "was I right?" and then "why?".
- **Skipping goes straight on,** without a result screen. The player never waits for something they did not ask for.
- **Playing together is a main strength.** Everyone plays on their own phone, the controls match the solo game, joining needs no typed code and it also works at a distance.
- **Together stays free to join.** The host's quota pays once, guests pay nothing, and it is never sold separately. Why: every guest is a possible new player.
- **Only the host pauses,** and nobody is punished for leaving the app.
- **The daily challenge is a gift.** It does not use up the free limit and it adds extra questions for that day.
- **Nothing the player can lose.** No streaks that break, no lives, no coins, no nagging. "Days played" never resets. Why: guilt brings people back once and then drives them away.
- **Compare with others only when it is kind and true.** Point out a rare hit, stay quiet about an easy miss, use real numbers only.
- **Do not push sign in.** Offer it after a purchase, when it protects something, and at most twice.

## Questions

Quality of the questions is the product. It may not drop to save cost or to suit tooling.

- **A question is good when an ordinary adult can know or guess it and the answer pleases them.** Leave out lesser known facts, award lists and film crews. Fewer questions are better than dull ones.
- **Direct wording.** One plain sentence; about one in five may have a short context first. The surprise belongs in the choice of fact and in the explanation. Why: the question is heard once, not read twice.
- **No decoration, nothing untrue** (founder, 2026-12-29). Applies to every new question, sound and song questions included, and to questions in posts and videos.
  - Ask the thing itself. No comparison or "as if" image, no mood words, no scene, no second fact, no talking to the player. Not "It sounds as if someone were sawing wood. Which big cat is it?" but "Which big cat makes this sound?"
  - Every sentence in the question has to be literally true. A song or a singer does not "advise you" to do anything.
  - Keep a detail only if the question would otherwise have more than one right answer or could not be understood. Test: take it out; if the same one answer is still right, leave it out.
  - Why: decoration tires and puts people off, and false claims cost trust.
- **No clue that gives the answer away, no ambiguity, no clichés.**
- **The mixed game is about half easy, and hard questions stay a small share** (founder, 2026-12-25). New questions follow the same balance. Why: people stay when they get answers right. The exact split is a detail of the code.
- **Difficulty is measured, not guessed.** Labels come from an independent blind rating, not from the author. If the chosen difficulty runs out, serve another one quietly and log it.
- **Multiple choice is the minority,** roughly a quarter. A number nobody can work out becomes multiple choice.
- **Every question has a source and passes a fact check.** Wikipedia and its citations first, then authorities in the field, never aggregators. If the check cannot run, the question waits.
- **The App Store serves only `approved` questions.** The beta may also serve `pending_review`. A machine may approve when every gate passes, so never claim that a person approves each question or that there are no mistakes.
- **No spoilers.** For titles still in cinemas use only what was known before release. No deaths, endings or twists.
- **Off limits: current politics and current wars.** History is fine, and so is crime in fiction. Real domestic political crime is out. Ukrainian questions also avoid the war since 2014 and relations with Russia.
- **Local questions are written in the language, not translated.** A native question about local life is served only to players of that language.
- **Very famous worlds belong in the mixed game too** (founder, 2026-12-25). The bar is the fame of Harry Potter. Niche fandoms stay in categories the player picks. Why: nearly everyone can enjoy the first kind, only fans the second.
- **Topics follow what people care about now.** Subcultures, hobbies, everyday life, reality shows. Choose extra categories from trend data and rotate them.
- **Podcasts, forums and other quizzes are inspiration only.** Never copy their questions.
- **Archive, do not delete.** Show the founder any bulk change of status or text of existing questions before it runs.
- **A new model or prompt in the pipeline needs a blind comparison and the founder's approval.** Why: the differences are real and tests do not catch them.
- **No model call during play where prepared data does the job.** Why: speed and cost per answer.
- **Any player can report a question,** in every version.

Recipes: [general questions](setup/general-corpus-recipe.md), [fresh entertainment](setup/fresh-entertainment-recipe.md), [the founder's taste, calibrated](research/question-quality-founder-calibration-2026-07-09.md).

## With kids

- **The parent is the player.** The section uses the normal game screens. No kids interface, child accounts or child profiles.
- **Age is a setting of the content** (4 to 6, 7 to 9, 10 to 12), never a property of a person. Why: we do not want data about children.
- **Fun for a child is not fun for an adult.** Own body, building bricks, games, food. No textbook facts, small numbers only, and never babyish.
- **Never "for kids" in the name, subtitle, icon, store pictures or keywords.** Why: Apple reserves that for its Kids Category, which we do not enter.

## Money

- **Free is generous and there is never a hard paywall.** Do not tighten limits to force a purchase. Why: people pay for something they already enjoy.
- **The goal is a limit on voice only** (founder, 2026-12-25): play without voice is not limited, voice has a monthly allowance. Why: voice is what makes Trubbo different and what costs us money to run. Works this way for everyone from version 1.4 up since 2026-12-30; older versions keep counting all questions.
- **A free trial is possible, but not now** (founder, 2026-12-25). Propose it when work on the subscription comes up. Why: it may help people decide, but it is not needed today.
- **No new things to buy** without the founder; there are already enough. At most three purchase options on one screen.
- **Never say "unlimited"** about something that has a number behind it.
- **A custom pack always delivers the full number of questions that was paid for.** A pack shared with a friend can be played once and is not copied.
- **No rewards for paying,** no badges for buyers, no paid categories.
- **Prices and limits are the founder's decision.** Current values live in [app switches](setup/app-switches.md), not here.

## Releases and testers

- **Every App Store version goes to everybody at once.** No phased rollout.
- **Strict before the App Store, lighter for beta.** An App Store build gets the full set of checks, a small beta build a quick one. Why: slow checks on every beta cost more than they catch.
- **TestFlight builds only when the founder asks,** and the founder tries a new feature before other testers do.
- **Unfinished work hides behind a switch.** The App Store build contains no tester tools.
- **Versions already on phones must keep working.** The server never breaks them.
- **Alert the founder only when real players are affected.**

How it is done: [release flow](setup/release-flow.md).

## How we talk about Trubbo

- **Say what Trubbo is and why it is fun,** not what changed in the last version. Nobody cares where a button moved.
- **Questions checked against sources** is our steady claim. Use it often, never stretch it to "no mistakes".
- **No prices on social media, no competitor names, no mocking of ordinary quizzes, no hard selling.**
- **"For the road" is allowed everywhere** (founder, 2026-12-25). On social media judge whether it suits the post, and give the car as one example among others. Why: driving is a real use, but Trubbo is not only for the car.
- **No series numbers in posts** that mean nothing to the viewer.
- **Speak to one person,** gender neutral, in every language.
- **Few store pictures, one idea each:** fun verified questions first, then voice, a quick game, playing together. Always the real app.
- **No paid ads or services without the founder's approval.**

## Measuring

- **A new feature ships with its event in the same pull request:** the server allowlist, the app event and [the event list](product/analytics-events.md).
- **Never record what a person said or who they are.** No transcripts, answers, names or e-mails. The age band is a setting of the quiz, not of the player.

## Decided against, for now

Do not propose these again unless the founder reopens them: a hosted or conversational quiz, push notifications, streaks, home screen widget, Live Activity, interrupting Trubbo while it speaks, clips of real songs in questions (our own and free sounds are open since 2026-12-26, #267 — sound questions), loyalty gifts and stamps, paid categories, quiz as a service for companies, question translation on screen.
