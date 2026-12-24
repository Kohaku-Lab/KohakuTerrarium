"""What nearly lines up on a web page: measure.py URL [--click CSS]... [--out FOLDER]

Lists, for what is really drawn (the ink of words and icons, the edges of boxes):

- ``left`` / ``right``: outer edges of rows in one region that are 2 to 12 px apart
- ``middle``: things in one row whose middles, and whose lines of writing, differ
- ``corner``: a filled button not as far from the side as from the edge above or below it

and with ``--seen``, which takes a round box at the edge the eye sees (its blurred weight):

- ``weight``: the only icon of a button too far left or right by its weight
- ``nested``: a round corner in another one whose radius is not the outer one less the gap

It draws each of them as guide lines on a picture. A hit is a place to look at, not a
fault: an indent can be meant. ``lines`` and ``draw`` work on any page of Playwright.
"""

import argparse
import json
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

DRAWN = Path(__file__).with_name("drawn.js").read_text(encoding="utf-8")
SIZES = {"1440": (1440, 900), "1180": (1180, 820), "390": (390, 844)}
COLOURS = ("#5ad1ff", "#ff6b6b")

GUIDES = """({ found, colours }) => {
  const box = document.createElement("div")
  box.id = "page-lines"
  box.style.cssText = "position:fixed;inset:0;z-index:2147483647;pointer-events:none"
  const put = (css) => { const e = document.createElement("div"); e.style.cssText = "position:absolute;" + css; box.append(e) }
  found.forEach((f) => {
    const all = [...f.a, ...f.b]
    const [t, b] = [Math.min(...all.map((d) => d.t)) - 6, Math.max(...all.map((d) => d.b)) + 6]
    const [l, r] = [Math.min(...all.map((d) => d.l)) - 6, Math.max(...all.map((d) => d.r)) + 6]
    ;[f.a, f.b].forEach((side, i) => {
      if (!f.at) { if (!i) put(`left:${side[0].l}px;top:${side[0].t}px;width:${side[0].r - side[0].l}px;height:${side[0].b - side[0].t}px;outline:1px dashed ${colours[1]}`) }
      else if (f.rule === "middle") put(`left:${l}px;width:${r - l}px;top:${f.at[i]}px;border-top:0.7px solid ${colours[i]}`)
      else put(`top:${t}px;height:${b - t}px;left:${f.at[i]}px;border-left:0.7px dashed ${colours[i]}`)
    })
  })
  document.body.append(box)
}"""


def lines(
    page: Page,
    skip: str = "",
    inside: str = "",
    near: float = 2.0,
    far: float = 12.0,
    off: float = 1.0,
    seen: bool = False,
) -> list[dict]:
    """The hits of the page as it is now.

    ``inside`` selects the one part to look at (else an open dialog, or the page),
    ``skip`` the parts to leave out. ``seen`` measures round things as the eye sees them.
    """
    how = {"skip": skip, "inside": inside, "near": near, "far": far, "off": off}
    return page.evaluate(DRAWN, {**how, "seen": seen})["found"]


def draw(page: Page, found: list[dict], path: Path) -> None:
    """A picture of the page with the lines of ``found`` on it."""
    page.evaluate(GUIDES, {"found": found, "colours": COLOURS})
    page.screenshot(path=str(path))
    page.evaluate("() => document.getElementById('page-lines')?.remove()")


def tell(hit: dict) -> str:
    one, other = (" + ".join(d["name"] for d in hit[k][:2]) for k in ("a", "b"))
    return (
        f"{hit['rule']:6} {hit['by']:+6.1f}  {hit['region']}: {other}  against  {one}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url")
    parser.add_argument("--click", action="append", default=[], help="opened first")
    parser.add_argument("--skip", default="", help="CSS of parts to leave out")
    parser.add_argument("--inside", default="", help="CSS of the one part to look at")
    parser.add_argument("--size", choices=SIZES, action="append")
    parser.add_argument("--seen", action="store_true", help="round things by eye")
    parser.add_argument("--light", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("page-lines"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for size in args.size or SIZES:
            wide, high = SIZES[size]
            page = browser.new_page(
                viewport={"width": wide, "height": high},
                color_scheme="light" if args.light else "dark",
                device_scale_factor=2,
                has_touch=size == "390",
                is_mobile=size == "390",
            )
            page.goto(args.url, wait_until="networkidle")
            for one in args.click:
                page.locator(one).first.click()
                page.wait_for_timeout(600)
            found = lines(page, args.skip, args.inside, seen=args.seen)
            draw(page, found, args.out / f"{size}.png")
            text = json.dumps(found, ensure_ascii=False, indent=1)
            (args.out / f"{size}.json").write_text(text, encoding="utf-8")
            print(f"{size}: {len(found)}", *map(tell, found), sep="\n  ")
        browser.close()


if __name__ == "__main__":
    main()
