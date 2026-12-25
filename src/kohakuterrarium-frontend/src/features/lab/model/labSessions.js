/**
 * Running sessions for the lab: each session with the saved session it
 * records into, its creatures (privileged first), channels, channel and wire
 * edges, status counts and the most urgent status; and the measures of their
 * tiles. Pure.
 */

import { asksUser } from "@/features/session/model/creatureStatus"
import { HOST_SITE, sortHosts } from "@/features/cluster/hosts"

const STATUS_RANK = { error: 5, busy: 4, paused: 3, idle: 2, stopped: 1, away: 0 }

/** Tile geometry (px); `graphLow` is the graph area of a creature alone, `graph` of a team. */
export const TILE = Object.freeze({
  minWidth: 340,
  gap: 14,
  head: 34,
  summary: 46,
  graph: 196,
  graphLow: 96,
})

/** The status a whole session shows: the most urgent of its creatures, "away" when all are. */
export function sessionStatus(creatures) {
  if (!creatures.length) return "stopped"
  let best = "away"
  for (const c of creatures) if ((STATUS_RANK[c.status] ?? 0) > STATUS_RANK[best]) best = c.status
  return best
}

/** One entry per session of `model` (buildGraphModel output), called as `nameOf(id, name)` says. */
export function buildSessions(model, nameOf = (_id, name) => name) {
  return model.sessions.map((s) => {
    const creatures = model.creatures
      .filter((c) => c.sessionId === s.id)
      .sort((a, b) => Number(b.privileged) - Number(a.privileged))
    const counts = {}
    for (const c of creatures) {
      const key = asksUser(c) ? "asks" : c.status
      counts[key] = (counts[key] || 0) + 1
    }
    const busy = creatures.filter((c) => c.status === "busy")
    const hosts = sortHosts([...new Set(creatures.map((c) => c.hostId || HOST_SITE))])
    return {
      id: s.id,
      name: nameOf(s.id, s.name),
      savedName: s.savedName || "",
      hosts: hosts.length ? hosts : [HOST_SITE],
      creatures,
      channels: model.channels.filter((c) => c.sessionId === s.id),
      edges: model.edges.filter(
        (e) => e.sessionId === s.id && (e.kind === "channel" || e.kind === "wire"),
      ),
      size: creatures.length,
      counts,
      status: sessionStatus(creatures),
      // Whoever works here waits for the service of its model.
      outage: busy.length > 0 && busy.every((c) => c.outage),
      channelIds: [...s.channelIds],
    }
  })
}

/** What stands beside `summary` on a card: the session's name, or its creatures where that says the same. */
export function nameBeside(session, summary) {
  return session.name === summary ? session.creatures.map((c) => c.name).join(", ") : session.name
}

/** Columns of tiles in a region `width` wide. */
export function tileColumns(width) {
  return Math.max(1, Math.floor((width + TILE.gap) / (TILE.minWidth + TILE.gap)))
}

/**
 * Height of each tile's graph area, in the order of `sessions`: low for a
 * creature alone, unless a team shares its row of `columns` tiles.
 */
export function graphHeights(sessions, columns) {
  const own = sessions.map((s) => (s.size > 1 || s.channels.length ? TILE.graph : TILE.graphLow))
  return own.map((_, i) => {
    const start = i - (i % columns)
    return Math.max(...own.slice(start, start + columns))
  })
}
