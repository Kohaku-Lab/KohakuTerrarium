/** Where the figure of a conversation stands: on the composer, or beside it on the lower edge of the chat. */

/** The air between her and what she stands beside. */
export const MARGIN = 12
const BESIDE = 8
// The dock gets wider and narrower as jobs come and go; she moves only in steps of this.
const DOCK_STEP = 200

const within = (value, least, most) => Math.max(least, Math.min(most, value))
const meets = (part, from, to) => part.left < to && part.right > from

/**
 * All in px from the upper left corner of the chat. `width` and `height` are those of the chat,
 * `left`, `right` and `top` those of the composer, `size` is her width and `tall` the height she
 * may take. `parts` lie over the chat (`{left, right, top, bottom, dock}`): she makes way for them.
 * `at` is the left end the user gave her, or null for her own place at the right end.
 * Returns `from` and `to`, the ends of what she stands on, its height `floor`, her left end `x`,
 * whether she is `beside` the composer, whether she has no room (`squeezed`), and how much is free
 * on each side of her (`before`, `after`), up to the next part.
 */
export function groundOf({ width, height, left, right, top, size, tall, parts = [] }, at = null) {
  const middle = at + size / 2
  const aside =
    (at !== null && middle < left && besideComposer(0, left - BESIDE)) ||
    (at !== null && middle > right && besideComposer(right + BESIDE, width))
  return withRoom(aside || onComposer())

  function withRoom(spot) {
    const { from, to, floor, x } = spot
    const near = parts.filter((part) => part.top < floor && part.bottom > floor - tall)
    const ends = near.filter((part) => part.left < x).map((part) => part.right)
    const starts = near.filter((part) => part.left >= x).map((part) => part.left)
    const before = Math.max(0, x - Math.max(from, ...ends))
    return { ...spot, before, after: Math.max(0, Math.min(to, ...starts) - x - size) }
  }

  function besideComposer(from, to) {
    if (to - from < size) return null
    const x = within(at, from, to - size)
    const over = parts.filter((part) => meets(part, x, x + size) && part.bottom > height - tall)
    // On the dock she has a place as well; a window leaves none.
    const floor = Math.min(height, ...over.map((part) => part.top))
    if (over.some((part) => !part.dock) || floor < tall) return null
    return { from, to, floor, x, beside: true, squeezed: false }
  }

  function onComposer() {
    const wanted = at === null ? right - MARGIN - size : within(at, left, right - size)
    const spot = { from: left, to: right, floor: top, beside: false, squeezed: false }
    const near = parts.filter((part) => part.top < height && part.bottom > top - tall)
    const over = near.filter((part) => meets(part, wanted, Math.min(wanted + size + MARGIN, right)))
    if (!over.length) return { ...spot, x: wanted }
    const ends = over.map((part) =>
      part.dock ? right - Math.ceil((right - part.left) / DOCK_STEP) * DOCK_STEP : part.left,
    )
    // On a narrow composer she stands at its left end, as long as she is clear of them there.
    const before = Math.max(left, Math.min(...ends) - MARGIN - size)
    if (before + size <= Math.min(...over.map((part) => part.left))) return { ...spot, x: before }
    const behind = Math.max(...over.map((part) => part.right)) + MARGIN
    return behind + size <= right ? { ...spot, x: behind } : { ...spot, x: left, squeezed: true }
  }
}
