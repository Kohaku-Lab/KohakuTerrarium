/** What is inside a session, for the header line, the jar and the sheet that shows it all. Pure functions. */

import { creatureStatus } from "@/features/session/model/sessionModel"

const isPresent = (row) => row.status !== "away"

/** A creature's status in the graph's words: busy, idle, stopped or away. */
export function insideStatus(creature, busy) {
  const status = creatureStatus(creature)
  if (status !== "running") return status
  return busy ? "busy" : "idle"
}

function waitsForService(rows) {
  const busy = rows.filter((row) => row.busy)
  return busy.length > 0 && busy.every((row) => row.busy === "outage")
}

/** What a whole session does, for its `CreatureMark`: "processing" while one of its creatures is, "outage" when each that works waits for the service of its model, stopped when all are, "away" when all are; otherwise those that are away do not count. */
export function sessionState(rows) {
  const all = rows.filter((row) => row.kind === "creature")
  const creatures = all.filter(isPresent)
  if (all.length && !creatures.length) return "away"
  if (waitsForService(creatures)) return "outage"
  if (creatures.some((row) => row.busy)) return "processing"
  return creatures.length && creatures.every((row) => row.status === "stopped") ? "stopped" : "idle"
}

/**
 * The session's state in one line, as its parts `[string key, params]`: how many
 * work, or that all are idle; one creature alone has just its status. While some
 * are away it is how many do what.
 */
export function stateLine(rows) {
  const all = rows.filter((row) => row.kind === "creature")
  const creatures = all.filter(isPresent)
  if (all.length && !creatures.length) return [["machine.awayShort", {}]]
  const busy = creatures.filter((row) => row.busy).length
  if (creatures.length < all.length) {
    const stopped = creatures.filter((row) => !row.busy && row.status === "stopped").length
    return [
      ["lab.count.working", { n: busy }],
      ["touch.session.countIdle", { n: creatures.length - busy - stopped }],
      ["touch.session.countStopped", { n: stopped }],
      ["machine.countAway", { n: all.length - creatures.length }],
    ].filter(([, { n }]) => n)
  }
  if (creatures.length === 1) {
    if (creatures[0].status === "stopped") return [["touch.session.stopped", {}]]
    if (waitsForService(creatures)) return [["outage.state", {}]]
    return [[busy ? "touch.session.busy" : "touch.session.idle", {}]]
  }
  const n = creatures.length
  return [busy ? ["touch.session.someBusy", { n, busy }] : ["touch.session.allIdle", { n }]]
}

/** The tools of the sheet, in display order: `{ id, icon, open: "tab" | "widget" | "side", label }`; `label` is a string key of its own. */
export const INSIDE_TOOLS = [
  { id: "files", icon: "i-carbon-document-multiple-01", open: "side", label: "touch.files.title" },
  { id: "canvas", icon: "i-carbon-image", open: "widget" },
  { id: "graph", icon: "i-carbon-network-3", open: "tab" },
  { id: "terminal", icon: "i-carbon-terminal", open: "side" },
  { id: "screen", icon: "i-carbon-screen", open: "side" },
  { id: "search", icon: "i-carbon-search", open: "widget" },
  { id: "usage", icon: "i-carbon-meter", open: "widget" },
  { id: "scratchpad", icon: "i-carbon-notebook", open: "widget" },
  { id: "plugins", icon: "i-carbon-plug", open: "widget" },
  { id: "status", icon: "i-carbon-dashboard", open: "tab" },
  { id: "debug", icon: "i-carbon-debug", open: "tab" },
  { id: "settings", icon: "i-carbon-settings", open: "tab" },
]
