"""Makes the pictures of the README, dark and light, wide and tall.

    python tools/readme/make.py OUTPUT [NAME ...]

Needs Playwright with Chromium, Pillow, and the site's own `npm install`.
"""

import io
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import product
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, sync_playwright

SITE = Path(__file__).parents[2]
NAMES = ("story", "spawn", "join", "kin", "body")
FORMS = ("wide", "tall")
LANGUAGES = ("en", "zh", "zh-CN")
THEMES = ("dark", "light")


class Quiet(SimpleHTTPRequestHandler):
    """Serves the repository, with the type a browser wants for modules."""

    extensions_map = SimpleHTTPRequestHandler.extensions_map | {
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".webp": "image/webp",
        ".json": "application/json",
    }

    def log_message(self, *args) -> None:
        """Keeps the terminal free of requests."""


def shot(page: Page) -> Image.Image:
    data = page.locator("body").screenshot(omit_background=True)
    return Image.open(io.BytesIO(data)).convert("RGBA")


def main() -> None:
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    names = sys.argv[2:] or NAMES
    handler = partial(Quiet, directory=str(SITE.parent))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/site/tools/readme/picture.html"
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            for name, form, language, theme in product(names, FORMS, LANGUAGES, THEMES):
                page = browser.new_page(
                    viewport={"width": 900, "height": 700},
                    device_scale_factor=2,
                    reduced_motion="reduce",
                )
                page.goto(
                    f"{base}?name={name}&form={form}&lang={language}&theme={theme}"
                )
                page.wait_for_selector("body[data-ready]")
                kind = "svg" if name == "story" else "webp"
                file = target / f"{name}-{form}-{theme}-{language}.{kind}"
                if name == "story":
                    file.write_text(page.evaluate("file_()"), encoding="utf-8")
                else:
                    page.evaluate("step_(0.5)")
                    page.wait_for_timeout(600)
                    shot(page).save(file, quality=86, method=6)
                print(f"{file.name}: {file.stat().st_size // 1024} KB", flush=True)
                page.close()
            browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
