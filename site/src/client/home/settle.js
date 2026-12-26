import { NARROW } from '../../graph/world.js'

/** On a wide stage one jar stands beside the other: spreads the nodes over the width, those of one jar next to each other. */
function line(world, nodes, at, group, side) {
  const middle = new Map()
  for (const id of new Set(group.values())) {
    const own = nodes.filter((node) => group.get(node.id) === id).map((node) => at.get(node.id)[0])
    middle.set(id, own.reduce((sum, x) => sum + x, 0) / own.length)
  }
  const order = [...nodes].sort((a, b) => middle.get(group.get(a.id)) - middle.get(group.get(b.id)) || group.get(a.id) - group.get(b.id) || at.get(a.id)[0] - at.get(b.id)[0])
  order.forEach((node, i) => (at.get(node.id)[0] = side + ((world.w - 2 * side) * (i + 0.5)) / order.length))
}

/** Finds places where nothing overlaps: linked nodes near each other, separate jars apart, all of it under water. */
export function settle(world) {
  const nodes = [...world.nodes.values()].filter((node) => node.goal)
  const group = new Map(world.components().flatMap((ids, i) => ids.map((id) => [id, i])))
  const links = new Set([...world.edges.values()].filter((edge) => edge.goal).flatMap((edge) => [`${edge.a} ${edge.b}`, `${edge.b} ${edge.a}`]))
  const at = new Map(nodes.map((node) => [node.id, [node.tx, node.ty]]))
  const near = world.r * 3.5
  const top = world.level * world.h + world.r + 8
  const bottom = world.h - world.r - 74
  const side = world.r + 30
  if (world.w >= NARROW) line(world, nodes, at, group, side)
  for (let round = 0; round < 160; round += 1) {
    for (const a of nodes) for (const b of nodes) {
      if (a.id >= b.id) continue
      const [p, q] = [at.get(a.id), at.get(b.id)]
      const dx = q[0] - p[0] || 0.5
      const dy = (q[1] - p[1]) * 0.72 || 0.5
      const far = Math.hypot(dx, dy)
      const small = a.kind !== 'creature' || b.kind !== 'creature'
      const want = group.get(a.id) !== group.get(b.id) ? near * 1.65 : near * (small ? 0.8 : 1.1)
      const force = far < want ? (far - want) * 0.25 : links.has(`${a.id} ${b.id}`) ? (far - want) * 0.06 : 0
      for (const [spot, sign] of [[p, 1], [q, -1]]) {
        spot[0] += (dx / far) * force * sign
        spot[1] += (dy / far) * force * sign
      }
    }
    for (const spot of at.values()) {
      spot[0] = Math.max(side, Math.min(world.w - side, spot[0]))
      spot[1] = Math.max(top, Math.min(bottom, spot[1]))
    }
  }
  const across = [...at.values()].map((spot) => spot[0])
  const shift = world.w / 2 - (Math.min(...across) + Math.max(...across)) / 2
  for (const [id, [x, y]] of at) world.move(id, [(x + shift) / world.w, y / world.h])
}
