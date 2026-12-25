# Trubbo: security and threat model

What we protect, from whom, which rules follow, and what we deliberately leave alone. The aim is balance: strict where a mistake costs money, privacy or trust, relaxed everywhere else.

**This repository is public.** Do not write an unfixed weakness into a file, issue, pull request or commit message. Report it to the founder directly and publish only once the fix is live. Outside reports: please use the contact on trubbo.app, not a public issue.

## How to use this page

- **A security fix to sign in, ownership or purchases does not wait for permission.** Fix it, add a test that fails without the fix, report it afterwards. Changes to prices, limits or what a player can do go to the founder first.
- **Every finding needs an attacker, a path and a loss.** If you cannot name all three, it is not a finding.
- **Check the "do not worry" list** before you add a check, a limit or a dialog. Protection that gets in the way of an honest player is a defect too.

## What we protect

| What | Loss if it fails | Where it lives |
|---|---|---|
| Purchases and entitlements | Free paid content, or a paying player without what they bought | `apps/quiz-agent/app/usage/`, `apps/quiz-pack-api/app/api/v1/` |
| Player identity and data | Someone reads or changes another person's quizzes, packs or answers | `apps/quiz-agent/app/auth/`, `apps/quiz-agent/app/api/session_auth.py` |
| Our spend on AI and voice | A script runs up the bill or empties the voice budget for everyone | `app/usage/caps.py`, `app/rate_limit.py`, `app/order_budget.py` |
| Production data and the question corpus | Months of checked questions, orders and accounts | Postgres on the server, backups elsewhere |
| Admin endpoints | Anyone can approve, import or generate questions | `verify_admin_key` in quiz-agent, `require_admin` in quiz-pack-api |
| Secrets | All of the above at once | Server environment, GitHub secrets, local ignored files |
| The repository, CI and the release pipeline | Foreign code in the app or on our machines | `.github/workflows/`, `infra/hetzner/` |

## Who we defend against

1. **A script on the internet** that finds an open endpoint and uses it for free. The most likely attacker, and the reason for [#65 (authenticate production endpoints)](issues/issue-65-security-harden-production-endpoints.md).
2. **A curious or cheating player** with a proxy who changes identifiers, replays a purchase or asks for somebody else's data.
3. **A stranger with a pull request** who wants their code to run in our CI.
4. **A compromised dependency or a leaked key.**
5. **Ourselves:** a hurried migration, bulk script or deploy. This has the largest realistic impact on data.

## Rules: identity and ownership

- **Identity comes from the token, never from the request body.** Anonymous players prove a genuine app and device through App Attest, accounts use Sign in with Apple. Access tokens are short, refresh tokens rotate and reuse revokes the whole family.
- **A token that is present but invalid is refused.** It never falls back to a weaker path.
- **Every route that reads or changes a player's thing checks the owner** through the shared gate (`require_session_ownership` and its siblings). A stranger gets 404, not 403, so existence is not revealed. Background: [#144 (session route authorization)](issues/issue-144-session-route-authorization.md).
- **A new route has an auth dependency from the first commit.** A deliberately public route says why in its docstring and returns only what anyone may see.
- **Every admin route checks the admin key** (`verify_admin_key` in quiz-agent, `require_admin` in quiz-pack-api). Where the whole router is for admins, put the check on the router. The comparison takes constant time and a missing key on the server closes the route.

## Rules: purchases

- **The server decides what was bought.** It verifies the signed Apple transaction or the shared secret of the webhook. The app's word is never enough.
- **One transaction pays once.** Every grant is idempotent on the transaction id, and refunded or revoked transactions do not count.
- **The product decides the amount.** The number of questions comes from the server's product table, not from the request.
- **An unknown store environment is refused.** Production accepts Sandbox on purpose, because TestFlight testers and App Review buy there. Never "harden" it to production only. The cost of test orders is held down by a weekly cap per account.
- **When we are unsure, a paying player keeps what they paid for** and we sort it out afterwards.

## Rules: spend

- **Every route that calls a paid service has sign in, a rate limit per address and a daily cap per player.** Add the cap in the same change as the route.
- **Pack generation has a ceiling on spend and on attempts,** and every retry path asks the same place. See [#145 (pack order spend ceiling)](issues/issue-145-pack-order-spend-ceiling.md).
- **Caps let the player through when the counter itself fails.** This is a choice: a short database problem must not swallow somebody's answer. Sign in, ownership, admin and purchase checks do the opposite and refuse.
- **Limit the length of every text input** and treat player text inside a prompt as data, never as instructions.
- **The client address is trusted only from our own proxy.** Do not read forwarding headers anywhere else.

## Rules: player data

- **Collect the least that works.** No name or e-mail from Sign in with Apple, no transcripts or answers in analytics, no data about children.
- **Voice recordings are not kept.** The only exception is the test version, with the tester's consent.
- **Deletion and export stay complete.** A new table that stores anything about a player is added to account erasure (`account_service.py`) and to the export (`data_export.py`) in the same change.
- **Logs and errors carry no personal data or secrets.** The player sees a general message, the detail stays in our logs.
- **Text that other players will see is cleaned and short,** such as a name in a game together.
- **A new outside service that receives player data** needs the founder's approval and a change to the privacy policy.

## Rules: production data

- **The database is reachable only from the server itself.** Backups are encrypted, kept elsewhere and tested by restoring them. See [backups](setup/db-backup.md).
- **Migrations only add.** Removing comes one release later. Never downgrade the production database.
- **Bulk changes start with a dry run and a way back.** Questions are archived, not deleted.
- **Ask the founder before anything irreversible** to paid content or player data.

## Rules: secrets

- **Never in the repository, a log, a command's output, a screenshot or a pull request.** Use ignored local files, the server environment and GitHub secrets.
- **A leaked secret is replaced, not just deleted.** Git history and caches keep it.
- **One key per purpose with the smallest rights.** The founder creates keys, in company accounts.
- **Never print or read environment files to "check" them.** Check that a name exists, not its value.

## Rules: public repository, CI and releases

- **Everything lands on `main` through a reviewed pull request.** The admin bypass is for emergencies.
- **The iOS check may run on our own Mac, so foreign code never runs there without a person reading it first.** Read the whole change, including workflows, build scripts, tests and packages, before you approve a run. Never relax the approval setting for outside contributors.
- **Never use `pull_request_target` to check out or run code from a pull request,** and give no secrets to jobs that build one.
- **Workflows get the smallest token rights.** Pin outside actions to a commit.
- **Release and deploy jobs start only from our own branches.** The server deploys only commits that are already on `main` and rolls back by itself when the new version is not healthy.
- **Signing certificates live outside this repository.** The App Store build contains no tester tools or debug screens.
- **Before you publish a file, assume a stranger reads it.** No tester names or contacts, no private links, no exports with player data.

## What we do not worry about

Do not add protection for these unless the founder asks or the situation changes.

- **Targeted attacks by a state or a well funded group.** We rely on Apple, GitHub and the hosting provider there.
- **A player cheating at their own quiz:** looking up answers, a second phone in a game together, a modified app that shows a better score. There are no prizes.
- **Hiding what is public anyway:** source code, the API description, endpoint names, bundle ids, the public categories.
- **Somebody copying single questions they were served.** We protect bulk access to the corpus, not each question.
- **A player talking the grader into accepting their own answer.** It changes only their own result. It matters as soon as text reaches another player, a tool or a paid order.
- **Guessing random identifiers.** They are long enough. Leaking one is a different matter.
- **Exact counting of the free limit.** A few extra free questions are fine, a wrongly blocked player is not.
- **A few extra anonymous accounts** from one determined person.
- **Large denial of service attacks** beyond rate limits, and shared rate limit storage while there is a single server.
- **Testers buying for free in Sandbox,** within the weekly cap.
- **Extra confirmation dialogs, forced sign in, certificate pinning, jailbreak detection or obfuscation.** They cost honest players and maintenance more than they bring.

## When this page must change

Change it in the same pull request when we add prizes or money between players, public profiles or free text between strangers, accounts for children, a second server, a new service that receives player data, or outside contributors with write access.

More: [incident runbook](setup/incident-runbook.md), [server](../infra/hetzner/README.md), and the auth plans [#60 (anonymous identity)](issues/issue-60-auth-phase1-anonymous-identity.md), [#61 (Sign in with Apple)](issues/issue-61-auth-phase2-sign-in-with-apple.md), [#91 (low severity bundle)](issues/issue-91-auth-low-severity-bundle.md).
