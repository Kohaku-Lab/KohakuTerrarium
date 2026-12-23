"""Makes the pictures shown beside a shared link, into `src/assets/cards/`.

    python tools/cards/make.py

Needs Playwright with Chromium (the `browser-use` extra of KohakuTerrarium), the
site's own `npm install`, and a font with Chinese characters.
"""

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = Path(__file__).parents[2]
CARDS = SITE / "src" / "assets" / "cards"
NAMES = ("home", "build")
LANGUAGES = ("en", "zh-TW", "zh-CN")
SIZE = {"width": 1200, "height": 630}


class Quiet(SimpleHTTPRequestHandler):
    """Serves the repository, with the type a browser wants for modules."""

    extensions_map = SimpleHTTPRequestHandler.extensions_map | {
        ".js": "text/javascript",
        ".mjs": "text/javascript",
    }

    def log_message(self, *args) -> None:
        """Keeps the terminal free of requests."""


def main() -> None:
    CARDS.mkdir(parents=True, exist_ok=True)
    handler = partial(Quiet, directory=str(SITE.parent))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/site/tools/cards/card.html"
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport=SIZE, reduced_motion="reduce")
            for name in NAMES:
                for language in LANGUAGES:
                    page.goto(f"{base}?name={name}&lang={language}")
                    page.wait_for_selector("body[data-ready]")
                    target = CARDS / f"{name}-{language}.png"
                    page.screenshot(path=target)
                    print(f"{target.name}: {target.stat().st_size // 1024} KB")
            browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
