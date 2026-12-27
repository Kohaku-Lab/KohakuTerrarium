"""The message box of a phone: the text and one row of buttons, whatever goes on in the chat."""

import time

# The rows of what can be pressed or written below the conversation, each by the names of
# its parts, and what of it is too small for a finger or not whole on the screen.
_BELOW = """() => {
  const seen = (one) => one.checkVisibility({ visibilityProperty: true }) && one.offsetWidth
  const talks = ".kt-transcript-viewport, .kt-v2-chatcol--empty > .flex-1"
  const talk = [...document.querySelectorAll(talks)].find(seen)
  if (!talk) return { rows: [], wrong: ["no conversation yet"] }
  const end = talk.getBoundingClientRect().bottom
  const parts = [...document.querySelectorAll("[data-test=touch-main] :is(button, textarea)")]
    .filter((one) => seen(one) && one.getBoundingClientRect().top >= end)
  const zoom = document.documentElement.currentCSSZoom || 1
  const rows = []
  const wrong = []
  for (const one of parts) {
    const { left, right, top, bottom, width, height } = one.getBoundingClientRect()
    const name = one.dataset.test || one.getAttribute("aria-label") || one.tagName
    const middle = (top + bottom) / 2 / zoom
    const row = rows.find((row) => Math.abs(row.middle - middle) < 16)
    if (row) row.names.push(name)
    else rows.push({ middle, names: [name] })
    const small = one.tagName === "BUTTON" && Math.min(width, height) < 43.5
    if (small || left < 0 || right > innerWidth + 1 || bottom > innerHeight + 1) wrong.push([name, left, top, width, height].join(' '))
  }
  return { rows: rows.map((row) => row.names), wrong }
}"""


def has_two_rows(page) -> None:
    """The box is the text and one row below it, each part of it whole and large enough."""
    page.locator("[data-test=chat-folder]:visible").wait_for(timeout=30_000)
    # The conversation comes, and the buttons grow into their size, when the page is new.
    until = time.monotonic() + 15
    while (found := page.evaluate(_BELOW)) and time.monotonic() < until:
        if len(found["rows"]) == 2 and not found["wrong"]:
            return
        page.wait_for_timeout(100)
    raise AssertionError(found)
