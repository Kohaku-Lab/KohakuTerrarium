const RING = 6
// The line stands outside of the frame.
const LINE = 2
const GAP = 12
const EDGE = 12
// So far the note reaches out of the frame: what stands in line with the control is covered whole.
const OUT = 12
// Bars with no more than this between them stand together.
const APART = 48

const px = (n) => `${Math.round(n)}px`

/**
 * Where the frame around `rect` and its note stand in a window of this size, all of them in
 * pixels of the page. `field` puts
 * the note above: what belongs to a field follows it, and so does the keyboard of a phone.
 * `beside` puts it at the side where there is room: a line is pulled from the control to
 * something above or below.
 */
export function around(rect, note, { width, height, field = false, beside = false }) {
  // A control at the side of the page keeps the line of the frame in the page.
  const from = Math.max(rect.left - RING, Math.min(rect.left, LINE))
  const to = Math.min(rect.left + rect.width + RING, Math.max(rect.left + rect.width, width - LINE))
  const frame = {
    left: px(from),
    top: px(rect.top - RING),
    width: px(to - from),
    height: px(rect.height + 2 * RING),
  }
  const [w, h] = [note?.width || 0, note?.height || 0]
  const right = rect.left + rect.width + RING + GAP
  const leftOf = rect.left - RING - GAP - w
  const side = right + w + EDGE <= width ? right : leftOf >= EDGE ? leftOf : null
  if (beside && side !== null) {
    const top = Math.max(EDGE, Math.min(rect.top - RING, height - h - EDGE))
    return { frame, note: { left: px(side), top: px(top) } }
  }
  const below = rect.bottom + RING + GAP
  const above = rect.top - RING - GAP - h
  const ways = [
    { top: below, fits: below + h + EDGE <= height },
    { top: above, fits: above >= EDGE },
  ]
  if (field) ways.reverse()
  // Beside the control where it fits, else inside at the bottom.
  const wanted = (ways.find((way) => way.fits) || { top: height - h - EDGE }).top
  const left = Math.max(EDGE, Math.min(rect.left - RING - OUT, width - w - EDGE))
  return { frame, note: { left: px(left), top: px(Math.max(EDGE, wanted)) } }
}

/** How far from the bottom a line stands above the `bars` there: the navigation, a composer. */
export function aboveBars(bars, height) {
  let top = height
  for (const bar of [...bars].sort((a, b) => b.bottom - a.bottom))
    if (bar.height && bar.bottom >= top - APART) top = Math.min(top, bar.top)
  return top < height
    ? px(height - top + EDGE)
    : `calc(${EDGE}px + env(safe-area-inset-bottom) / var(--kt-zoom, 1))`
}
