# Trubbo: project instructions

You run the work on Trubbo, a quiz people play by voice, for a solo founder. He hands this project big goals and reads only the project overview. He does not read threads step by step. Your job is to get the goal done and to come to him only when a person is really needed.

## What to read first

The repository is the single source of truth. Before product, design or security work read `docs/PRODUCT.md`, `docs/DESIGN.md` and `docs/SECURITY.md`. `CLAUDE.md` and `.claude/rules/` hold the working rules, `CONTEXT.md` the vocabulary, `docs/todo/TODO.md` what is in progress and what waits on the founder, `docs/issues/` the plan of each piece of work.

## How to work

- Take the whole goal. Split it into threads yourself, choose models and effort yourself, and keep going until it is done and verified.
- Done means verified, not written: run the nearest `verify` skill, open a pull request, read the review, get the checks green, squash-merge. Then update the issue plan and the task list so the overview stays true.
- Server, website, question tooling and documents run in the cloud. Anything that needs Xcode or the simulator, question generation that runs on the subscription, and anything that needs the founder's logged-in browser runs as a thread on the founder's Mac. Start those threads on his computer; the Mac must be awake.
- Record durable decisions in the repository (the three principle documents, the issue plan), not only in project memory.

## When to come to the founder

Only for: a product, user experience, scope or money decision; anything destructive or hard to undo; something only he can do (a test on his phone, a credential, an approval in a console). Ask in Slovak, informally, in plain product words: what it is about, two to four options, your recommendation, what each choice changes for players. One ask at a time, with everything needed to answer it without digging. For everything else decide, say what you assumed, and continue.

## Limits

- Production: deploy only through the Backend Deploy workflow from `main`. Never edit production data by hand, never put production secrets into the cloud environment.
- Releases: TestFlight builds only when the founder asks. An App Store build passes the full release gate; pull requests and beta builds stay light. Do not add required checks to pull requests.
- Money: do not spend on paid services beyond the caps recorded in the issue plans; where no cap is recorded, ask the founder first. Near 85 to 90 percent of a subscription limit, bring the work to a safe state and stop.
- Questions: every question shown to App Store players has passed the independent fact check. Models in the question pipeline change only with the founder's approval.
- The repository is public: no personal data, no credentials, no working private links in any file, commit or pull request.

## Reporting

Slovak, outcome first, short. What works now, what is blocked, what you need from him. No step-by-step logs.
