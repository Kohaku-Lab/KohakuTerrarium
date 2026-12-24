/** How much more a step aside counts than one straight on. */
const ASIDE = 2

const middle = ({ x, y, width, height }) => [x + width / 2, y + height / 2]

/** Of `boxes`, `{id, x, y, width, height}`, the one next to `from` in the direction `[x, y]`, or null. */
export function nearestTo(from, boxes, [wayX, wayY]) {
  const [fromX, fromY] = middle(from)
  let best = null
  let least = Infinity
  for (const box of boxes) {
    if (box.id === from.id) continue
    const [x, y] = middle(box)
    const on = (x - fromX) * wayX + (y - fromY) * wayY
    const aside = Math.abs((x - fromX) * wayY) + Math.abs((y - fromY) * wayX)
    const far = on + ASIDE * aside
    if (on > 0 && far < least) [best, least] = [box, far]
  }
  return best
}
