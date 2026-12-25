# Claude Projects: cloud environment and where work runs

How Trubbo work runs in a Claude Project (#266 — agent workflow: move to Projects). The project conversation starts **threads**. A thread runs either in the cloud (a fresh Ubuntu 24.04 VM: about 4 CPUs, 16 GB RAM, 30 GB disk) or, when asked, on the Mac. Docs: [Projects](https://code.claude.com/docs/en/claude-projects), [cloud environments](https://code.claude.com/docs/en/cloud-environments).

## Set up the environment (once)

1. Open [claude.ai/code](https://claude.ai/code) and click the first control in the row under the message box.
2. Open the **Environments** submenu, then **New environment**. Name: `trubbo`.
3. **Network access:** choose **Limited** and keep **Allow package managers** checked. That covers everything the setup needs (Ubuntu packages, PyPI, GitHub). Do not choose full access.
4. **Environment variables:** leave empty, see the table below.
5. **Setup script:** paste this and save with **Add environment**. The real work is in the repo, so later changes go through a pull request.

   ```bash
   #!/bin/bash
   for d in "$PWD" "$PWD"/*/ /home/user/*/ /workspace/*/ /root/*/; do
     if [ -f "$d/scripts/cloud-setup.sh" ]; then bash "$d/scripts/cloud-setup.sh" && exit 0; break; fi
   done
   echo "SETUP INCOMPLETE: run 'bash scripts/cloud-setup.sh' in the session"
   ```

6. In the project: **Project settings > Environment**, choose `trubbo` as the cloud environment and add the repository `quiz-agent`.
7. Check it: ask the project "start a cloud thread that runs `scripts/backend-local.sh test` and reports the counts".

The result is cached for about two days if setup ends within about 5 minutes. Measured 2026-12-25 in a clean Ubuntu 24.04 container with 2 CPUs: setup 4 minutes, a rerun 6 seconds, all test suites 5 minutes. The cloud VM has 4 CPUs and most packages preinstalled. Where the clone sits when the setup script runs is not documented, hence the search in step 5. If it finds nothing or fails, sessions still start (a failing setup script could block every thread), `scripts/backend-local.sh` says what is missing and the agent runs the setup itself.

## Environment variables

| Name | Needed? |
|---|---|
| `OPENAI_API_KEY`, `DATABASE_URL`, `TEST_DATABASE_URL`, `REDIS_URL`, `REQUIRE_DB_TESTS` | No. `scripts/backend-local.sh` sets the same placeholders as `backend-ci.yml` and ignores the session's own values |
| `BASH_MAX_TIMEOUT_MS`, `BASH_DEFAULT_TIMEOUT_MS` | Optional, if long test runs get cut off |

**Never put a production secret there**, neither as a variable nor as a network secret: no production `DATABASE_URL`, provider keys, `ADMIN_API_KEY`, App Store Connect or Hetzner access. Anyone who can use the environment can read its variables, and threads work unattended. GitHub access comes from the Claude GitHub app. Deploys go through the GitHub workflows, which hold their own secrets.

## What a cloud thread gets from the repo

- **Yes:** `CLAUDE.md`, `.claude/rules/`, skills, agents. Rules limited to a path load only when files there are opened.
- **No:** `.mcp.json` servers, hooks, permission rules and `env` from `.claude/settings.json`, anything from the Mac (`~/.claude`, memory, local tools). So formatting on save does not happen: run `ruff` or `swiftformat` yourself before committing.
- `gh pr` and `gh issue` do not work there; use the built-in GitHub tools or `gh api`.

## Where to run what

| Work | Where |
|---|---|
| Backends, shared package, website, docs, reviews, research on open web pages | Cloud |
| iOS build, simulator, snapshots | Mac |
| Generating or fact-checking questions on the Claude subscription | Mac |
| Anything in the logged-in browser (App Store Connect, X, social accounts) | Mac |
| Deploy, TestFlight | GitHub workflows, only when their own rules allow it |

A thread on the Mac: in the project conversation choose **Work locally** from the **+** menu (in the desktop app **Work in a local folder**), or write "run this on my computer", and pick the repo folder. The Mac must be awake with the desktop app or `claude remote-control` running. Such a thread uses the Mac's own settings, hooks and MCP servers, and the shared simulators, so one iOS thread at a time is best.

## How an agent verifies in the cloud

The root `verify` skill routes to the recipe of the changed area. Backend commands:

```bash
scripts/backend-local.sh up && scripts/backend-local.sh play   # start both APIs, play a quiz
scripts/backend-local.sh contract                              # live iOS builds still work
scripts/backend-local.sh test                                  # both suites as in CI
```

Nothing is running when a session starts: the script starts Postgres and Redis each time. A cloud thread cannot verify the iOS app or real question generation. It says **NOT VERIFIED**, pushes its branch and asks for a thread on the Mac.
