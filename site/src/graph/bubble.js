/** Finds the place for what a creature says. */
const GAP = 12
const EDGE = 6
/** What it costs to stand elsewhere than above the speaker: less than covering a name, more than covering a line. */
const ASIDE = 18

/** What a bubble must not cover: `[left, top, right, bottom, weight]`. */
function taken(world, speaker) {
  const boxes = []
  for (const n of world.nodes.values()) {
    if (!n.goal) continue
    if (n.kind !== 'creature') {
      boxes.push([n.tx - n.hw - 4, n.ty - n.hh - 4, n.tx + n.hw + 4, n.ty + n.hh + 4, 30])
      continue
    }
    const wide = world.r * 1.2
    const name = n.el.offsetWidth / 2 + 4
    boxes.push([n.tx - wide, n.ty - wide, n.tx + wide, n.ty + world.r, n === speaker ? 60 : 40])
    if (world.labels) boxes.push([n.tx - name, n.ty + world.r, n.tx + name, n.ty + world.r + world.lines, 40])
  }
  for (const e of world.edges.values()) {
    if (!e.goal) continue
    const [a, b] = [world.nodes.get(e.a), world.nodes.get(e.b)]
    const mx = (a.tx + b.tx) / 2 + (b.ty - a.ty) * e.bend
    const my = (a.ty + b.ty) / 2 - (b.tx - a.tx) * e.bend
    for (let i = 1; i < 24; i += 1) {
      const u = i / 24
      const x = (1 - u) ** 2 * a.tx + 2 * u * (1 - u) * mx + u * u * b.tx
      const y = (1 - u) ** 2 * a.ty + 2 * u * (1 - u) * my + u * u * b.ty
      boxes.push([x - 5, y - 5, x + 5, y + 5, 4])
    }
  }
  return boxes
}

/** The side of the speaker, and the shift along it, where a bubble of `w` by `h` covers least. */
export function bestSpot(world, id, w, h) {
  const n = world.nodes.get(id)
  const boxes = taken(world, n)
  const { r } = world
  const below = world.labels ? r + world.lines + 2 : r
  const sides = {
    above: [(k) => -w * k, () => -r * 1.2 - GAP - h],
    right: [() => r * 1.2 + GAP, (k) => -h * k],
    left: [() => -r * 1.2 - GAP - w, (k) => -h * k],
    below: [(k) => -w * k, () => below + GAP],
  }
  let best = null
  for (const [rank, [side, [across, down]]] of Object.entries(sides).entries()) {
    const flat = side === 'above' || side === 'below'
    const size = flat ? w : h
    const rim = Math.min(20 / size, 0.4)
    for (const k of [0.5, 0.35, 0.65, 0.2, 0.8, rim, 1 - rim]) {
      const [dx, dy] = [across(k), down(k)]
      const [x, y] = [n.tx + dx, n.ty + dy]
      const out = Math.max(0, EDGE - x) + Math.max(0, x + w + EDGE - world.w) + Math.max(0, -world.headroom - y) + Math.max(0, y + h - world.h)
      const covered = boxes.reduce((sum, [l, t, right, b, weight]) => (x < right && x + w > l && y < b && y + h > t ? sum + weight : sum), 0)
      const cost = out * 10 + covered + rank * ASIDE + Math.abs(k - 0.5)
      if (!best || cost < best.cost) best = { cost, side, dx, dy, tail: size * k }
    }
  }
  return best
}
