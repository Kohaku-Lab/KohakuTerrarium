/**
 * The ports of the graph's nodes and which of them a connection joins. They
 * follow the direction of the drawing: "right" has what comes in on the left
 * side and what goes out on the right, "down" has them on the upper and the
 * lower edge. A ring is a channel, a diamond the answer of a turn. Pure.
 */

export const DIRECTIONS = Object.freeze(["right", "down"])

/** Per node kind: port → whether it leads out, its form, and its place along its edge (px) per direction. */
export const PORTS = Object.freeze({
  creature: {
    hear: { form: "ring", at: { right: 26, down: 104 } },
    take: { form: "diamond", at: { right: 53, down: 156 } },
    say: { out: true, form: "ring", at: { right: 26, down: 104 } },
    give: { out: true, form: "diamond", at: { right: 53, down: 156 } },
  },
  channel: {
    in: { form: "ring", at: { right: 17, down: 76 } },
    out: { out: true, form: "ring", at: { right: 17, down: 76 } },
  },
  // A folded group shows no ports; its lines meet the middle of its edges.
  aggregate: {
    in: { at: { right: 38, down: 104 } },
    out: { out: true, at: { right: 38, down: 104 } },
  },
})

/** Edge of the node a port lies on: "left" | "right" | "top" | "bottom". */
export function portSide(kind, port, direction) {
  const { out } = PORTS[kind][port]
  if (direction === "down") return out ? "bottom" : "top"
  return out ? "right" : "left"
}

/** Middle of a port on the canvas. */
export function portPoint(box, { kind, port }, direction) {
  const { out, at } = PORTS[kind][port]
  return direction === "down"
    ? { x: box.x + at.down, y: out ? box.y + box.height : box.y }
    : { x: out ? box.x + box.width : box.x, y: box.y + at.right }
}

const middle = (box, direction) =>
  direction === "down" ? box.y + box.height / 2 : box.x + box.width / 2

function endsOf(edge, kinds, boxes, direction) {
  if (!kinds.has(edge.source) || !kinds.has(edge.target) || edge.kind === "lineage") return null
  const end = (id, port, folded) => {
    const kind = kinds.get(id)
    return { id, kind, port: PORTS[kind][port] ? port : folded }
  }
  const run = (from, out, to, into) => [end(from, out, "out"), end(to, into, "in")]
  if (edge.kind === "wire") return run(edge.source, "give", edge.target, "take")
  // Who both speaks and hears has one line; it runs the way the two lie.
  const [a, b] = [boxes.get(edge.source), boxes.get(edge.target)]
  const heard =
    edge.kind === "channel" &&
    (edge.mode === "listen" ||
      (edge.mode === "both" && a && b && middle(a, direction) > middle(b, direction)))
  return heard
    ? run(edge.target, "out", edge.source, "hear")
    : run(edge.source, "say", edge.target, "hear")
}

/** `edges` with `ends` ([out, in], each {id, kind, port}) on every one that joins two ports. */
export function withPorts({ nodes, edges }, boxes, direction) {
  const kinds = new Map(nodes.map((n) => [n.id, n.kind]))
  return edges.map((e) => {
    const ends = endsOf(e, kinds, boxes, direction)
    return ends ? { ...e, ends } : e
  })
}
