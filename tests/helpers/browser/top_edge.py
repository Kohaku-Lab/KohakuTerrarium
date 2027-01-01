"""What an iPhone finds at the top edge of a page, by the rules of its browser engine.

From the home screen of iOS 27 the system blurs the top of a page, unless WebKit finds an element there whose
colour it can give the line of the clock (`LocalFrameView::fixedContainerEdges`). It looks in
the middle, 4 px below the top, through what is not fixed, and reads the colour from the style.
An element with a fixed place that comes or goes makes it look again.
"""

import io

from PIL import Image

from tests.helpers.waiting import wait_until_sync

# The element WebKit takes and its colour; what is wrong with it, where it takes none.
FOUND = """() => {
  const own = [...document.adoptedStyleSheets]
  const all = new CSSStyleSheet()
  all.replaceSync("* { pointer-events: auto !important }")
  document.adoptedStyleSheets = [...own, all]
  const under = document.elementsFromPoint(innerWidth / 2, 4)
  document.adoptedStyleSheets = own
  const placed = (one) => ["fixed", "sticky"].includes(getComputedStyle(one).position)
  const hit = under.map((one) => {
    while (one && !placed(one)) one = one.parentElement
    return one
  }).find(Boolean)
  if (!hit) return { fault: "nothing with a fixed place" }
  const style = getComputedStyle(hit)
  const { width, height } = hit.getBoundingClientRect()
  const pen = document.createElement("canvas").getContext("2d")
  pen.fillStyle = style.backgroundColor
  pen.fillRect(0, 0, 1, 1)
  const [red, green, blue, alpha] = pen.getImageData(0, 0, 1, 1).data
  const fault =
    width < innerWidth * 0.9 ? "too narrow"
    : height <= 10 ? "too low"
    : alpha < 192 || style.opacity < 0.1 || style.visibility !== "visible" ? "see-through"
    : style.backdropFilter && style.backdropFilter !== "none" ? "of glass"
    : ""
  const isNew = hit !== window.lastTopEdge
  window.lastTopEdge = hit
  return { fault, isNew, color: [red, green, blue] }
}"""


def _painted(page) -> list[int]:
    """The colour of the page at its top edge, left and right of the middle."""
    width = page.viewport_size["width"]
    row = {"x": 0, "y": 1, "width": width, "height": 2}
    picture = Image.open(io.BytesIO(page.screenshot(clip=row))).convert("RGB")
    return list(picture.getpixel((picture.width // 2, 0)))


def expect_new_top_edge(page) -> None:
    """Another element than at the last look lies there, so that WebKit looks again."""
    wait_until_sync(
        lambda: page.evaluate(FOUND)["isNew"], what="a new top edge", timeout=10
    )


def check_top_edge(page) -> None:
    """The line of the clock has the colour that the top of the page has now."""

    def same():
        found = page.evaluate(FOUND)
        assert not found["fault"], f"an iPhone blurs the top: {found['fault']}"
        return max(abs(a - b) for a, b in zip(found["color"], _painted(page))) <= 2

    wait_until_sync(same, what="the colour of the top edge", timeout=10)
