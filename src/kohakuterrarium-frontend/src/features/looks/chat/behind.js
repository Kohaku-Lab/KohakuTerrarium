/** Which part of the end of a conversation stands behind a figure at the lower edge of it. */

// One for all: every range that lives makes each change of the page slower.
let range = null

/** Whether `node` stands below everything before it in `element`: then what is above it needs no look. */
function isStacked(element, node) {
  const { position, float } = getComputedStyle(node)
  return (
    ["static", "relative"].includes(position) &&
    float === "none" &&
    getComputedStyle(element).display === "block"
  )
}

/** The boxes of what can be read in `element` below `top`: the lines of its text, its pictures and its marks. */
function* readable(element, top) {
  for (let node = element.lastChild; node; node = node.previousSibling) {
    if (node.nodeType === Node.TEXT_NODE) {
      if (!node.data.trim()) continue
      range ??= document.createRange()
      range.selectNodeContents(node)
      yield* range.getClientRects()
    } else if (node.nodeType === Node.ELEMENT_NODE) {
      const box = node.getBoundingClientRect()
      if (box.height && box.bottom <= top) {
        if (isStacked(element, node)) return
        continue
      }
      if (node.firstChild) yield* readable(node, top)
      else if (box.width && box.height) yield box
    }
  }
}

/**
 * How much of `boxes` (`{left, right, height}`, standing on `floor`) the rows of
 * `list` reach into, in px, with the rows moved down until the last one ends at `end`.
 */
export function behind(list, boxes, floor, end) {
  const last = list.lastElementChild?.getBoundingClientRect()
  if (!last) return 0
  const moved = end - last.bottom
  const highest = Math.max(...boxes.map((box) => box.height))
  let most = 0
  const top = floor - highest - moved
  for (let row = list.lastElementChild; row; row = row.previousElementSibling) {
    const { height, bottom } = row.getBoundingClientRect()
    if (height && bottom <= top) break
    for (const line of readable(row, top))
      for (const { left, right, height: high } of boxes)
        if (line.left < right && line.right > left)
          most = Math.max(most, line.bottom + moved - (floor - high))
  }
  return most
}
