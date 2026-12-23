/**
 * The ports of the graph's nodes and which of them a connection joins. What
 * comes in is on the left, what goes out on the right; a ring is a channel, a
 * diamond is the answer of a turn. Pure.
 */

/** Per node kind: port → side, height of its middle in the node (px), form. */
export const PORTS = Object.freeze({
  creature: {
    hear: { side: "left", y: 26, form: "ring" },
    take: { side: "left", y: 53, form: "diamond" },
    say: { side: "right", y: 26, form: "ring" },
    give: { side: "right", y: 53, form: "diamond" },
  },
  channel: {
    in: { side: "left", y: 17, form: "ring" },
    out: { side: "right", y: 17, form: "ring" },
  },
  // A folded group shows no ports; its lines meet the middle of its sides.
  aggregate: {
    in: { side: "left", y: 38 },
    out: { side: "right", y: 38 },
  },
})

/** Middle of a port on the canvas. */
export function portPoint(box, { kind, port }) {
  const { side, y } = PORTS[kind][port]
  return { x: side === "left" ? box.x : box.x + box.width, y: box.y + y }
}

/**
 * Channels whose members that both speak and hear are drawn as hearing: those
 * with somebody who only speaks and nobody who only hears.
 */
function hearingChannels(edges) {
  const modes = new Map()
  for (const e of edges)
    if (e.kind === "channel") {
      if (!modes.has(e.target)) modes.set(e.target, new Set())
      modes.get(e.target).add(e.mode)
    }
  return new Set([...modes].filter(([, m]) => m.has("send") && !m.has("listen")).map(([id]) => id))
}

function endsOf(edge, kinds, hearing) {
  const [a, b] = [kinds.get(edge.source), kinds.get(edge.target)]
  if (!a || !b || edge.kind === "lineage") return null
  const out = (id, port) => ({
    id,
    kind: kinds.get(id),
    port: PORTS[kinds.get(id)].out ? "out" : port,
  })
  const into = (id, port) => ({
    id,
    kind: kinds.get(id),
    port: PORTS[kinds.get(id)].in ? "in" : port,
  })
  if (edge.kind === "wire") return [out(edge.source, "give"), into(edge.target, "take")]
  const heard =
    edge.kind === "channel" &&
    (edge.mode === "listen" || (edge.mode === "both" && hearing.has(edge.target)))
  return heard
    ? [out(edge.target, "out"), into(edge.source, "hear")]
    : [out(edge.source, "say"), into(edge.target, "hear")]
}

/** The projection with `ends` ([out, in], each {id, kind, port}) on every edge that joins two ports. */
export function withPorts(projection) {
  const kinds = new Map(projection.nodes.map((n) => [n.id, n.kind]))
  const hearing = hearingChannels(projection.edges)
  return {
    ...projection,
    edges: projection.edges.map((e) => {
      const ends = endsOf(e, kinds, hearing)
      return ends ? { ...e, ends } : e
    }),
  }
}
