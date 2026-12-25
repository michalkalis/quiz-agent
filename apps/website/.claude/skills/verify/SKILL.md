---
name: verify
description: Verify a trubbo.app website change by building the site, opening the changed pages in a real browser on a phone and a desktop width, and looking at the screenshots.
---

# Verify the website

Works in the cloud (Chrome is preinstalled, `CHROME_PATH`) and on the Mac (Playwright's Chromium). How the site is built: `apps/website/README.md`.

## 1. Build

```bash
python3 apps/website/build.py
git status --short apps/website/public    # commit exactly these with the sources
```

The build stops on missing text keys and on dashes used as punctuation. CI fails when the committed `public/` does not match the sources. Do not run `--fresh-live` here: it calls the production API and is for the deploy only.

## 2. Open the pages

Name every page the change can affect, in **all** its languages. A change in `src/template.html` touches `index.html sk/index.html cs/index.html`; the legal shell all legal pages; `questions/…` is built from the topic pages.

```bash
uv run --no-project --with playwright==1.55.0 python apps/website/.claude/skills/verify/shoot.py \
  /tmp/website-shots index.html sk/index.html cs/index.html
```

It serves `public/`, saves a full-page picture at 390 and 1280 px and fails on horizontal overflow, a leftover `{{placeholder}}`, a broken image, a script error or a request to another host. Requests off the machine are blocked, so a check never counts as a visit and never reaches the production API.

## 3. Look

Open the pictures and look at the changed part. The script cannot see clipped or overlapping text, wrong colours or an ugly wrap. Compare with `docs/design/visual-style.md`; texts with `docs/design/copy-style.md`. "This page is also in English" over the Slovak and Czech page is normal in an English browser.

Something interactive changed (menu, reveal, play or join page): do the action in the browser too, with a short Playwright script or the browser tool. `play.html` and `join.html` need a real link token and the live API; without them only their empty state is verified, so say that.

A visible design change also needs the founder's choice from variants before it ships (`docs/design/visual-style.md`, rule 5).

## Verified means

The build is clean, `public/` is committed, the script printed `ok` for every named page and language, and you looked at each picture of the changed part. Give the picture paths in the report. Pictures not opened, or a language left out: **NOT VERIFIED**, with the reason, in the first line.
