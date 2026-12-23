/**
 * Room for opened nodes. A node opens where it lies: its left upper corner
 * stays, it grows to the right and downwards, and what it would cover moves
 * aside. Every place is computed from the closed drawing, so closing the node
 * gives all others their own places back. Pure.
 */

const GAP = 40
const overlap = (a0, a1, b0, b1) => Math.min(a1, b1) - Math.max(a0, b0)

/** `[{id, x, y, width, height, open: {width, height} | null}]` → Map(id → box as shown). */
export function withRoom(nodes, held = null) {
  const boxes = nodes.map((n) => ({ ...n, right: n.x + n.width, bottom: n.y + n.height }))
  const opened = boxes.filter((b) => b.open).sort((a, b) => a.x - b.x || a.y - b.y)
  for (const node of opened) {
    const [right, bottom] = [node.x + node.width, node.y + node.height]
    const wider = Math.max(0, node.open.width - node.width)
    const taller = Math.max(0, node.open.height - node.height)
    node.width = node.open.width
    node.height = node.open.height
    for (const b of boxes) {
      if (b === node || b.id === held) continue
      if (b.x >= right - 1) b.x += wider
      else if (b.y >= bottom - 1 && overlap(b.x, b.x + b.width, node.x, node.x + node.width) > 0)
        b.y += taller
    }
  }
  if (opened.length) part(boxes, held)
  return new Map(boxes.map((b) => [b.id, { x: b.x, y: b.y, width: b.width, height: b.height }]))
}

/** Whatever still lies over an opened node steps aside the shortest way. */
function part(boxes, held) {
  const weight = (b) => (b.id === held ? 2 : b.open ? 1 : 0)
  for (let round = 0; round < 60; round++) {
    let moved = false
    for (let i = 0; i < boxes.length; i++)
      for (let j = i + 1; j < boxes.length; j++) {
        const [a, b] =
          weight(boxes[i]) >= weight(boxes[j]) ? [boxes[i], boxes[j]] : [boxes[j], boxes[i]]
        if (!a.open && !b.open && round === 0) continue
        const ox = overlap(a.x, a.x + a.width, b.x, b.x + b.width)
        const oy = overlap(a.y, a.y + a.height, b.y, b.y + b.height)
        if (ox <= 0 || oy <= 0) continue
        moved = true
        if (ox <= oy) b.x += b.x + b.width / 2 < a.x + a.width / 2 ? -(ox + GAP) : ox + GAP
        else b.y += b.y + b.height / 2 < a.y + a.height / 2 ? -(oy + GAP) : oy + GAP
      }
    if (!moved) return
  }
}

/** The closed place of node `id` for a drop at `shown`, so that it is then shown there. */
export function closedPlace(nodes, id, shown) {
  let place = { ...shown }
  for (let i = 0; i < 8; i++) {
    const boxes = withRoom(nodes.map((n) => (n.id === id ? { ...n, ...place } : n)))
    const now = boxes.get(id)
    const [dx, dy] = [shown.x - now.x, shown.y - now.y]
    if (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5) return place
    place = { x: place.x + dx, y: place.y + dy }
  }
  return shown
}
