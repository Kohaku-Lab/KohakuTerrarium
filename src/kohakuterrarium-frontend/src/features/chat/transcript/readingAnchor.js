/**
 * Reading anchor: the line at the top of a scroll viewport, remembered as an element plus the
 * fraction of it that is above the viewport top, so a reflow (a width change) can put the same
 * line back at the top instead of keeping the old pixel offset.
 */

import { cssZoom, moveView } from "@/platform/textSize/cssZoom"

const styleOf = (element) => element.ownerDocument?.defaultView?.getComputedStyle(element)

/** Which child of a list whose children stand below each other is the first to end below `y`. */
function firstBelow(children, y) {
  let from = 0
  let to = children.length
  while (from < to) {
    const middle = (from + to) >> 1
    if (children[middle].getBoundingClientRect().bottom > y) to = middle
    else from = middle + 1
  }
  return from
}

// From this many children on it is worth asking whether they stand below each other.
const MANY = 16

/** The deepest block holding the line at `y`, or the first block below it when `y` is in a gap. */
function blockAt(parent, y) {
  const children = [...parent.children]
  const isList = children.length >= MANY && styleOf(parent)?.flexDirection === "column"
  for (const child of children.slice(isList ? firstBelow(children, y) : 0)) {
    const rect = child.getBoundingClientRect()
    if (!rect.height || (rect.top <= y && rect.bottom <= y)) continue
    if (styleOf(child)?.display === "inline") continue
    if (rect.top > y) return { element: child, rect }
    if (rect.bottom > y) return blockAt(child, y) ?? { element: child, rect }
  }
  return null
}

/** The anchor for the viewport's current top, or null when no content lies there. */
export function captureReadingAnchor(viewport) {
  if (typeof viewport?.getBoundingClientRect !== "function") return null
  const top = viewport.getBoundingClientRect().top
  const hit = blockAt(viewport, top)
  if (!hit) return null
  return {
    element: hit.element,
    fraction: Math.max(0, top - hit.rect.top) / hit.rect.height,
    below: Math.max(0, hit.rect.top - top),
  }
}

/** The message row after `row`, past what else stands between them. */
function nextRow(row) {
  let next = row?.nextElementSibling
  while (next && !next.hasAttribute("data-message-key")) next = next.nextElementSibling
  return next || null
}

/**
 * The anchor for content being added above the view: the line at the top when it belongs to a
 * message row; for when that line is drawn anew, where the next row starts and the distance to the end.
 */
export function capturePrependAnchor(viewport) {
  if (!viewport) return null
  const anchor = captureReadingAnchor(viewport)
  const row = anchor?.element.closest?.("[data-message-key]")
  const line = row ? anchor : null
  const next = nextRow(row)
  return {
    line,
    next: next && { element: next, top: next.getBoundingClientRect().top },
    height: line ? line.element.getBoundingClientRect().height : 0,
    fromEnd: viewport.scrollHeight - viewport.scrollTop,
  }
}

/** Put the view back after content was added above it. */
export function restorePrependAnchor(viewport, anchor) {
  if (!viewport || !anchor) return
  const { line, next, height, fromEnd } = anchor
  const same = line && Math.abs(line.element.getBoundingClientRect().height - height) < 1
  if (same && restoreReadingAnchor(viewport, line)) return
  if (next?.element.isConnected && viewport.contains(next.element)) {
    const moved = next.element.getBoundingClientRect().top - next.top
    moveView(viewport, moved / cssZoom(viewport))
    return
  }
  viewport.scrollTop = viewport.scrollHeight - fromEnd
}

/** Scroll `viewport` so the anchored line is back where it was; false when the anchor is gone. */
export function restoreReadingAnchor(viewport, anchor) {
  if (!viewport || !anchor?.element?.isConnected || !viewport.contains(anchor.element)) return false
  const rect = anchor.element.getBoundingClientRect()
  const top = viewport.getBoundingClientRect().top
  const delta = rect.top + anchor.fraction * rect.height - (top + anchor.below)
  if (Math.abs(delta) >= 0.5) moveView(viewport, delta / cssZoom(viewport))
  return true
}
