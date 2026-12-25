# Website visit counter (Cloudflare Web Analytics)

Counts visits, pages and referrers on trubbo.app without cookies. Part of #220 — App Store marketing (ASO). The site token is public (it sits in every page's source), not a secret.

## Create the site token (founder, company Cloudflare account)

1. Open https://dash.cloudflare.com and log in with hello@missinghue.com.
2. In the left menu open "Analytics & Logs", then "Web Analytics" (or search for "Web Analytics").
3. Click "Add a site".
4. In "Set up hostname" type `trubbo.app`, pick it in the box that appears, click "Done".
5. Open "Manage site" for trubbo.app. Do not add the snippet anywhere yourself.
6. In the snippet find `data-cf-beacon='{"token": "..."}'` and copy only the token between the quotes after `token`.
7. Send the token to the agent in chat.

## Where the token goes

`CF_ANALYTICS_TOKEN` in `apps/website/build.py`. Empty means no script, no Content-Security-Policy change and a privacy policy that says "no analytics". With a token, run `python3 apps/website/build.py` and commit `src/` and `public/` together: the script goes into every page footer and the share-link pages, the CSP allows `static.cloudflareinsights.com` (script) and `cloudflareinsights.com` (reporting), and the privacy policy in en/sk/cs names the counter.
