/** How a call ended that failed by nobody's fault: refused, or stopped with its creature. */

const REFUSED = [
  [/^permgate: tool (.+?) blocked by user \(deny\)\.$/, "chat.call.denied"],
  [/^permgate: tool (.+?) blocked by user \(.+\)\.$/, "chat.call.closed"],
  [/^permgate: no response for (.+?) within .+ — denied\.$/, "chat.call.unanswered"],
  [/^permgate: (.+?) did not run, because .+$/s, "chat.call.unanswered"],
]
const STOPPED = {
  "Agent stopped while this job was still running.": "chat.call.stoppedWithCreature",
  "The creature stopped this job.": "chat.call.stoppedByCreature",
  "User manually interrupted this job.": "chat.call.stoppedByYou",
}

/** What stands instead when the user of then was another person. */
const BY_OTHERS = {
  "chat.call.denied": "chat.call.deniedBy",
  "chat.call.stoppedByYou": "chat.call.stoppedBy",
}

const EXITED = /^(?:ERROR|Error): (?:Command|Python|Tool) exited with code (-?\d+)\s*(?:\n|$)/

/** The code a program ended with when that alone is why the call failed, or null. */
export function exitCode(result) {
  return typeof result === "string" ? (EXITED.exec(result.trim())?.[1] ?? null) : null
}

const SENDS = new Set(["send_channel", "group_send"])
const HELD = /"held_for": ?("(?:[^"\\]|\\.)+"|\[[^\]]+\])/

/** The machines that were away when the call sent its message, which waits for them; else "". */
export function heldFor({ name, status, result }) {
  if (!SENDS.has(name) || status !== "done" || typeof result !== "string") return ""
  const found = HELD.exec(result)
  return found ? [JSON.parse(found[1])].flat().join(", ") : ""
}

/** Whether the message of the call waits until its team, which was just coming back, is whole. */
export function waitsForTeam({ name, status, result }) {
  return SENDS.has(name) && status === "done" && /"team_comes_back": ?true/.test(result)
}

/** Whether `result` says that the call was refused, so that it never ran. */
export function wasRefused(result) {
  return Boolean(plainEnd(result)?.values.tool)
}

/**
 * The `key` and `values` of one line for the user, or null when `result` is something else.
 * `user` is the name of the person who was the user then, if that is not the reader.
 */
export function plainEnd(result, user = "") {
  const end = endOf(result)
  const other = user && end && BY_OTHERS[end.key]
  return other ? { key: other, values: { ...end.values, name: user } } : end
}

function endOf(result) {
  if (typeof result !== "string") return null
  const said = result.trim().replace(/^(?:ERROR|INTERRUPTED|CANCELLED): /, "")
  if (STOPPED[said]) return { key: STOPPED[said], values: {} }
  for (const [pattern, key] of REFUSED) {
    const found = pattern.exec(said)
    if (found) return { key, values: { tool: found[1] } }
  }
  return null
}
