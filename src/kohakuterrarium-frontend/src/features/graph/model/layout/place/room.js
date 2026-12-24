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

/** How far all nodes `ids` lie from their closed places; null when they moved apart or one is opened. */
export function sharedShift(closed, shown, ids) {
  let shift = null
  for (const id of ids) {
    const [a, b] = [closed.get(id), shown.get(id)]
    if (!a || !b || a.width !== b.width || a.height !== b.height) return null
    const own = { x: b.x - a.x, y: b.y - a.y }
    if (shift && (own.x !== shift.x || own.y !== shift.y)) return null
    shift = own
  }
  return shift
}

const close = (a, b) => Math.abs(a - b) < 0.5

/** How far a point on the rim of a closed node goes with the side it lies on. */
function rimShift(point, closed, shown) {
  const along = (at, start, size) =>
    close(point[at], closed[start] + closed[size])
      ? shown[start] + shown[size] - closed[start] - closed[size]
      : shown[start] - closed[start]
  return { x: along("x", "x", "width"), y: along("y", "y", "height") }
}

/**
 * A right-angled route laid out between two closed nodes, stretched to where
 * they are shown: each end stays on its side and at its place, the stretches
 * between keep their order. `ends`: [closed box, shown box] of the first and of
 * the last node; `label`: a point on the route that goes with its stretch.
 */
export function stretched(points, label, [first, last]) {
  const a = rimShift(points[0], ...first)
  const b = rimShift(points[points.length - 1], ...last)
  if (a.x === b.x && a.y === b.y) {
    const by = (p) => ({ x: p.x + a.x, y: p.y + a.y })
    return { points: points.map(by), label: label && by(label) }
  }
  const stretches = points
    .slice(1)
    .map((p, i) => ({ flat: close(points[i].y, p.y), from: points[i] }))
  // Two ends on one line need a step between them once they lie apart.
  if (stretches.length === 1) {
    const [p, q] = points
    const middle = { x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 }
    stretches.push(
      { flat: !stretches[0].flat, from: middle },
      { flat: stretches[0].flat, from: middle },
    )
  }
  const lies = stretches.map(({ flat, from }, i) => {
    const by = i === stretches.length - 1 ? b : a
    return { flat, at: flat ? from.y + by.y : from.x + by.x }
  })
  const [start, end] = [points[0], points[points.length - 1]]
  const out = [{ x: start.x + a.x, y: start.y + a.y }]
  for (let i = 1; i < lies.length; i++) {
    const [row, column] = lies[i].flat ? [lies[i], lies[i - 1]] : [lies[i - 1], lies[i]]
    out.push({ x: column.at, y: row.at })
  }
  out.push({ x: end.x + b.x, y: end.y + b.y })
  return { points: out, label: null }
}
