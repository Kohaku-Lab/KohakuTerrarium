/** What is inside a session, for the header line, the jar and the sheet that shows it all. Pure functions. */

import { creatureStatus } from "@/features/session/model/sessionModel"

const isAway = (creatures) => creatures.some((row) => row.status === "away")

/** A creature's status in the graph's words: busy, idle, stopped or away. */
export function insideStatus(creature, busy) {
  const status = creatureStatus(creature)
  if (status !== "running") return status
  return busy ? "busy" : "idle"
}

/** What a whole session does, for its `CreatureMark`: "processing" while one of its creatures is, stopped when all are, "away" with its machine. */
export function sessionState(rows) {
  const creatures = rows.filter((row) => row.kind === "creature")
  if (isAway(creatures)) return "away"
  if (creatures.some((row) => row.busy)) return "processing"
  return creatures.length && creatures.every((row) => row.status === "stopped") ? "stopped" : "idle"
}

/**
 * The session's state in one line as `[string key, params]`: how many work, or
 * that all are idle; one creature alone has just its status, and so has a
 * session whose machine is away.
 */
export function stateLine(rows) {
  const creatures = rows.filter((row) => row.kind === "creature")
  if (isAway(creatures)) return ["machine.awayShort", {}]
  const busy = creatures.filter((row) => row.busy).length
  if (creatures.length === 1) {
    if (creatures[0].status === "stopped") return ["touch.session.stopped", {}]
    return [busy ? "touch.session.busy" : "touch.session.idle", {}]
  }
  const n = creatures.length
  return busy ? ["touch.session.someBusy", { n, busy }] : ["touch.session.allIdle", { n }]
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
