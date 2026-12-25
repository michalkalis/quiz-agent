"""Serves apps/website/public, opens pages in a real browser on a phone and a
desktop width, saves screenshots and checks what a picture does not show (#266).

    uv run --no-project --with playwright==1.55.0 python \
      apps/website/.claude/skills/verify/shoot.py OUT_DIR index.html sk/index.html

Fails on: horizontal overflow, a leftover {{placeholder}}, a broken image, a
script error, a request to another host. Every such request is blocked.
"""

import functools
import http.server
import os
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

PUBLIC = Path(__file__).resolve().parents[3] / "public"
# The one external script the site allows (apps/website/README.md).
VISITOR_COUNTER = {"static.cloudflareinsights.com", "cloudflareinsights.com"}
WIDTHS = {"phone": (390, 844), "desktop": (1280, 900)}


def browser_path() -> str:
    """The cloud VM's Chrome for Testing, else the newest Playwright Chromium."""
    if os.environ.get("CHROME_PATH"):
        return os.environ["CHROME_PATH"]
    cache = Path.home() / "Library/Caches/ms-playwright"
    found = [
        p
        for p in cache.glob("chromium_headless_shell-*/*/chrome-headless-shell")
        if p.is_file()
    ]
    if not found:
        sys.exit("no browser: set CHROME_PATH or run `playwright install chromium`")
    return str(max(found, key=lambda p: int(p.parts[-3].rsplit("-", 1)[1])))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def main() -> int:
    out, pages = Path(sys.argv[1]), sys.argv[2:]
    if not pages:
        sys.exit("name at least one page, e.g. index.html")
    out.mkdir(parents=True, exist_ok=True)
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(PUBLIC))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    failed = False
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=browser_path())
        for page_path in pages:
            for name, (width, height) in WIDTHS.items():
                problems: list[str] = []
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("pageerror", lambda e: problems.append(f"script error: {e}"))

                def local_only(route) -> None:
                    # Nothing leaves this machine: a check must not count as a
                    # visit in the live statistics or call the production API.
                    url = route.request.url
                    if url.startswith((origin, "data:", "blob:")):
                        return route.continue_()
                    if urlsplit(url).hostname not in VISITOR_COUNTER:
                        problems.append(f"external request (blocked): {url}")
                    route.abort()

                page.route("**/*", local_only)
                response = page.goto(f"{origin}/{page_path}", wait_until="load")
                if response is None or not response.ok:
                    problems.append("page did not load")
                extra = page.evaluate(
                    "document.documentElement.scrollWidth - innerWidth"
                )
                if extra > 0:
                    problems.append(f"{extra} px of horizontal overflow")
                if "{{" in page.inner_text("body"):
                    problems.append("unfilled {{placeholder}}")
                # A lazy image has not loaded yet; scroll it in before judging.
                broken = page.evaluate(
                    """async () => {
                      const bad = [];
                      for (const i of document.images) {
                        i.loading = 'eager';
                        await i.decode().catch(() => bad.push(i.currentSrc || i.src));
                      }
                      return bad;
                    }"""
                )
                problems += [f"broken image: {src}" for src in broken]
                shot = out / f"{page_path.replace('/', '_')}-{name}.png"
                page.screenshot(path=str(shot), full_page=True)
                page.close()
                failed = failed or bool(problems)
                print(f"{'FAIL' if problems else 'ok  '} {page_path} {name}  {shot}")
                for problem in problems:
                    print(f"     {problem}")
        browser.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
