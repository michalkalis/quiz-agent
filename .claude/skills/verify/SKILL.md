---
name: verify
description: Check a finished change by using it for real (call the running API, open the built page, drive the app, generate a sample), not only by unit tests. Run before each commit except docs-only or test-only changes, and before saying that work is done. Routes to the recipe of the area that changed.
---

# Verify a change

Find what changed (`git diff --stat origin/main...HEAD` plus uncommitted files) and follow the recipe of **every** area it touches. Read the file directly if the skill is not listed: nested skills load only after a file in that directory was opened.

| Changed | Recipe | Cloud (Linux) | Mac |
|---|---|---|---|
| `apps/quiz-agent/**`, `packages/shared/**` | `apps/quiz-agent/.claude/skills/verify/SKILL.md` | yes | yes |
| `apps/quiz-pack-api/**`: API, orders, worker, migrations | `apps/quiz-pack-api/.claude/skills/verify/SKILL.md` | yes | yes |
| Question generation: `apps/quiz-pack-api/prompts`, `app/generation`, `app/orchestrator`, `app/verification`, `scripts/generate_pack.py` | same file, part "Question generation" | mocked pipeline only | yes (Claude subscription) |
| `apps/ios-app/**` | `apps/ios-app/.claude/skills/verify/SKILL.md` | **no** | yes (Xcode, simulator) |
| `apps/website/**` | `apps/website/.claude/skills/verify/SKILL.md` | yes | yes |
| `packages/shared/**` | both backend recipes; an API model change also needs `/verify-api` | yes | yes |
| `apps/social-studio/**` | no recipe yet: `npm test && npm run typecheck`, render the changed composition, look at it (cloud: pass `browserExecutable` /opt/pw-browsers/chromium_headless_shell; no voice, no prod rows) | yes | yes |
| `infra/**`, `.github/workflows/**`, scripts | run the script or its dry run; a workflow counts as verified only by its own run on the PR | depends | depends |

Cloud thread and the recipe says Mac: do what the cloud can do, push the branch, then ask the project to continue in a thread on the Mac (`docs/setup/claude-projects.md`). Do not stop at "tests pass".

## What counts as evidence

Counts: the request you sent and the real response, the relevant log lines, a screenshot **you looked at**, the generated questions with their fact-check verdicts, and for a bug fix the same steps failing before and passing after.

Does not count: unit tests alone, "it compiles", a green check whose steps were skipped, a mocked answer for the thing that changed, reading the code again.

Exercise the changed behaviour itself, and one way it can go wrong (bad input, missing token, empty result, slow or failed call). A generic smoke run that never touches the change proves nothing about it.

## Report

Put this in the PR description, and in the final reply:

```
VERIFIED: <what was exercised> → <what was observed>
NOT verified: <what and why, or "nothing">
```

Say **NOT VERIFIED** in the first line of the reply when a recipe could not run, a step was skipped, or the result was unclear. Name what is missing and where it can run. An honest "not verified" is a good result; a quiet one is a defect.

## Limits

- Never against production: no production database, no deploy, no real user data. Never read or copy `.env*`.
- No paid API calls to verify. The recipes run with placeholder keys on purpose.
- If a recipe is wrong or out of date, fix the recipe in the same PR.
