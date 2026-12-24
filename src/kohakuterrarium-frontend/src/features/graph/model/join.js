/** What pulling a line from one port to another makes. Pure. */

/** Port → the port it goes to, by the kind of the other node. */
const GOES_TO = Object.freeze({
  say: { channel: "in", creature: "hear" },
  hear: { channel: "out", creature: "say" },
  give: { creature: "take" },
  take: { creature: "give" },
  in: { creature: "say" },
  out: { creature: "hear" },
})

const OUTWARD = new Set(["say", "give", "out"])

const INTENT = { in: "send", out: "listen", give: "wire", say: "bridge" }

/**
 * The connection two ends (`{node, port}`; `node` is `{id, kind, creature,
 * channel}`) make, in the direction it runs: `{intent, source, target}` with
 * the intents of `connectionIntent`; null where the ports do not fit.
 */
export function joinOf(a, b) {
  if (!a?.node || !b?.node || a.node.id === b.node.id) return null
  if (GOES_TO[a.port][b.node.kind] !== b.port) return null
  const [source, target] = OUTWARD.has(a.port) ? [a, b] : [b, a]
  const intent = INTENT[target.port] || INTENT[source.port]
  return { intent, source: source.node, target: target.node }
}

/** Whether the connection exists already. A new channel between two creatures can always be made. */
export function isJoined({ intent, source, target }, edges) {
  if (intent === "send") return target.channel.senders.includes(source.id)
  if (intent === "listen") return source.channel.listeners.includes(target.id)
  if (intent === "wire")
    return edges.some((e) => e.kind === "wire" && e.source === source.id && e.target === target.id)
  return false
}

/** The port of `node` a line from `end` would go to, or null. */
export function matchingPort(end, node, edges) {
  const port = GOES_TO[end.port][node.kind]
  const join = port && joinOf(end, { node, port })
  if (!join || isJoined(join, edges)) return null
  if (join.intent !== "wire") return port
  // An answer is handed over inside one session only.
  return join.source.creature.sessionId === join.target.creature.sessionId ? port : null
}

/** The two sessions the connection makes one, or null. */
export function joinedSessions({ source, target }) {
  const [a, b] = [source, target].map((n) => (n.creature || n.channel).sessionId)
  return a === b ? null : [a, b]
}
