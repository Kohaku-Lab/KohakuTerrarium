/**
 * Creatures whose machine is away or does not answer: what the server tells of
 * that, and what can be done with a creature. Pure.
 */

/**
 * `{awaySince, held, silent}` of a creature row from the server, or null for one
 * that is there. `awaySince` is in ms, null when unknown; `held` is what its
 * machine does to it once it is back: "stop", "kill", "pause", with its whole session
 * "stop_session" or "end_session", or "".
 */
export function absenceOf(raw) {
  if (!raw || (raw.away_since == null && !raw.silent)) return null
  return {
    awaySince: raw.away_since ? raw.away_since * 1000 : null,
    held: raw.held || "",
    silent: !!raw.silent,
  }
}

/** Whether a stop of it is only noted for its machine. */
const stopWaits = (creature) =>
  ["stop", "kill", "stop_session", "end_session"].includes(creature.held)

/**
 * "start", "stop" or "" for a creature with this `status`. One whose machine is
 * away can be stopped, which its machine does later, and started only while such
 * a stop waits. An agent outside KT (`guest`) is not ours to start or stop.
 */
export function offeredAction(creature, status = creature.status) {
  if (creature.guest) return ""
  if (status !== "away") return status === "stopped" ? "start" : "stop"
  if (stopWaits(creature)) return "start"
  return creature.running === false ? "" : "stop"
}
