/**
 * Creatures whose machine is away or does not answer, or whose session did not
 * come back to it: what the server tells of that, and what can be done with a
 * creature. Pure.
 */

/**
 * `{error, said, againAt, path}` of a row whose session did not come back, else null.
 * `againAt` is when it is tried next, in ms, null when that waits for the user.
 */
export function notBackOf(raw) {
  const failed = raw?.return_failed
  if (!failed) return null
  const againAt = failed.again_at ? failed.again_at * 1000 : null
  return { error: failed.error, said: failed.said, againAt, path: failed.path }
}

/**
 * `{awaySince, held, silent, notBack}` of a creature row from the server, or null for one
 * that is there. `awaySince` is in ms, null when unknown; `held` is what its
 * machine does to it once it is back: "stop", "kill", "pause", with its whole session
 * "stop_session" or "end_session", or "". `notBack` is what `notBackOf` gives.
 */
export function absenceOf(raw) {
  const notBack = notBackOf(raw)
  if (!raw || (raw.away_since == null && !raw.silent && !notBack)) return null
  return {
    awaySince: raw.away_since ? raw.away_since * 1000 : null,
    held: raw.held || "",
    silent: !!raw.silent,
    notBack,
  }
}

/** Whether it is one of the server's own computer that did not come back: what it said
 * cannot be shown, and nothing keeps a message for it. */
export const isUnreadHere = (creature) => !!creature.notBack && creature.home_node === "_host"

/** Whether a stop of it is only noted for its machine. */
const stopWaits = (creature) =>
  ["stop", "kill", "stop_session", "end_session"].includes(creature.held)

/**
 * "start", "stop" or "" for a creature with this `status`. One whose machine is
 * away can be stopped, which its machine does later, and started only while such
 * a stop waits. One that did not come back is retried instead, and an agent
 * outside KT (`guest`) is not ours to start or stop.
 */
export function offeredAction(creature, status = creature.status) {
  if (creature.guest || creature.notBack) return ""
  if (status !== "away") return status === "stopped" ? "start" : "stop"
  if (stopWaits(creature)) return "start"
  return creature.running === false ? "" : "stop"
}
