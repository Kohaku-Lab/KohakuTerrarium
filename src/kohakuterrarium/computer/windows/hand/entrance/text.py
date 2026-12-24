"""The words on a page, as the page itself has them."""

from typing import Any

# Further apart than this share of their height, two pieces are not one line.
APART, SPACE = 0.8, 0.12
MOST_PIECES = 4000
# Each piece as text, left, top, width and height, the last four as shares of the page.
PIECES = """
(most) => {
  const found = [], wide = innerWidth, high = innerHeight
  const sign = /[SPACELESS]|[^\\sSPACELESS]+/g
  const seen = (element, x, y) => {
    let top = document.elementFromPoint(x, y)
    while (top && top.shadowRoot) {
      const inner = top.shadowRoot.elementFromPoint(x, y)
      if (!inner || inner === top) break
      top = inner
    }
    return Boolean(top) && (element.contains(top) || top.contains(element))
  }
  const add = (text, box, element) => {
    if (box.width < 2 || box.height < 4 || found.length >= most) return
    const x = box.left + box.width / 2, y = box.top + box.height / 2
    if (x < 0 || y < 0 || x >= wide || y >= high || !seen(element, x, y)) return
    found.push([text, box.left / wide, box.top / high, box.width / wide, box.height / high])
  }
  const outside = (box) => box.bottom < 0 || box.right < 0 || box.top > high || box.left > wide
  const walk = (root) => {
    const nodes = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT)
    for (let node = nodes.nextNode(); node && found.length < most; node = nodes.nextNode()) {
      if (node.nodeType === Node.ELEMENT_NODE) {
        if (node.shadowRoot) walk(node.shadowRoot)
        const typed = /^(INPUT|TEXTAREA)$/.test(node.tagName) && node.type !== "password"
        if (typed && node.value && !/^(checkbox|radio|range|color|file|hidden)$/.test(node.type))
          add(node.value.split("\\n")[0], node.getBoundingClientRect(), node)
        continue
      }
      const element = node.parentElement
      if (!element || !node.data.trim() || /^(SCRIPT|STYLE|NOSCRIPT)$/.test(element.tagName)) continue
      const range = document.createRange()
      range.selectNodeContents(node)
      if (outside(range.getBoundingClientRect())) continue
      if (!element.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue
      for (const match of node.data.matchAll(sign)) {
        range.setStart(node, match.index)
        range.setEnd(node, match.index + match[0].length)
        const box = range.getClientRects()[0]
        if (box) add(match[0], box, element)
      }
    }
  }
  if (document.body) walk(document.body)
  return found
}
"""

Piece = tuple[str, float, float, float, float]


def lines_of(pieces: list[Piece]) -> list[dict[str, Any]]:
    """Pieces that stand beside each other, as lines with parts like those of the
    reader of pictures; all in the same pixels."""
    lines: list[list[Piece]] = []
    for piece in pieces:
        if lines and _goes_on(lines[-1][-1], piece):
            lines[-1].append(piece)
        else:
            lines.append([piece])
    return [_line(line) for line in lines]


def beside(read: list[dict[str, Any]], known: list[dict[str, Any]]) -> list[dict]:
    """The lines read from a picture that ``known`` does not hold already."""
    return [line for line in read if 2 * _covered(line, known) < line["width"]]


def _covered(line: dict[str, Any], known: list[dict[str, Any]]) -> float:
    middle = line["y"] + line["height"] / 2
    ends = line["x"], line["x"] + line["width"]
    return sum(
        max(0, min(ends[1], one["x"] + one["width"]) - max(ends[0], one["x"]))
        for one in known
        if one["y"] <= middle <= one["y"] + one["height"]
    )


def _goes_on(last: Piece, piece: Piece) -> bool:
    (_, x, y, width, height), (_, next_x, next_y, _, next_height) = last, piece
    same_row = abs(y + height / 2 - next_y - next_height / 2) < height / 2
    return same_row and -height * SPACE <= next_x - x - width < height * APART


def _line(pieces: list[Piece]) -> dict[str, Any]:
    text, end = "", None
    for word, x, _, width, height in pieces:
        text += " " * (end is not None and x - end > height * SPACE) + word
        end = x + width
    left, top = min(p[1] for p in pieces), min(p[2] for p in pieces)
    right = max(p[1] + p[3] for p in pieces)
    bottom = max(p[2] + p[4] for p in pieces)
    whole = (text, left, top, right - left, bottom - top)
    return {**_boxed(whole), "parts": [_boxed(piece) for piece in pieces]}


def _boxed(piece: Piece) -> dict[str, Any]:
    text, x, y, width, height = piece
    return {
        "text": text,
        **{"x": round(x), "y": round(y)},
        **{"width": max(1, round(width)), "height": max(1, round(height))},
    }
