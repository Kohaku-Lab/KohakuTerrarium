/** Whether a point of the page lies on what is drawn of a figure. */

// Around the point, in widths of the picture: the air between two locks of hair counts.
const NEAR = 0.05
const DRAWN = 60
let dot = null

/** Whether `picture`, or `from` ({x, y, width, height}) of it, is drawn at `u`, `v` (0 to 1). */
function drawnAt(picture, from, u, v) {
  dot ??= Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext(
    "2d",
    { willReadFrequently: true },
  )
  const width = from.width * NEAR
  const height = from.height * NEAR
  dot.clearRect(0, 0, 1, 1)
  try {
    dot.drawImage(
      picture,
      from.x + u * from.width - width / 2,
      from.y + v * from.height - height / 2,
      width,
      height,
      0,
      0,
      1,
      1,
    )
    return dot.getImageData(0, 0, 1, 1).data[3] > DRAWN
  } catch {
    // A page may not look into pictures of another address: the middle of the box stands for her.
    dot = null
    return Math.abs(u - 0.5) < 0.3 && v > 0.15
  }
}

export function inBox(element, { x, y }) {
  const box = element.getBoundingClientRect()
  return x >= box.left && x < box.right && y >= box.top && y < box.bottom
}

/**
 * Whether `at` lies on `from` of `picture`, as large as `element`, and nothing lies over that there.
 */
export function touches(element, at, picture, from) {
  if (!inBox(element, at)) return false
  const box = element.getBoundingClientRect()
  if (!drawnAt(picture, from, (at.x - box.left) / box.width, (at.y - box.top) / box.height))
    return false
  // The pointer goes through her, so she is asked for only while the page is.
  element.style.pointerEvents = "auto"
  const top = document.elementFromPoint(at.x, at.y)
  element.style.pointerEvents = ""
  return element.contains(top)
}
