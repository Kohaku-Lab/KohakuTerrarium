/** The trigger whose notice tells that the server restarted. */
export const RESTARTED = "server_restart"

/** Whether a logged input is the note of a restart, as earlier versions store it. */
export const isRestartNote = (event) => event.source === "resume"

/**
 * A logged `inbound_message` as the activity that shows it: a message of another
 * creature as `activity:wire_inbound`, a firing as `trigger_fired`, the types
 * that sessions of earlier versions store, and what a page of the canvas sent as
 * `activity:page_message`. Any other event is returned as it is.
 */
export function asShown(event) {
  const notice = event.notice
  if (event.type !== "inbound_message" || !notice) return event
  const type = notice.activity === "trigger_fired" ? notice.activity : `activity:${notice.activity}`
  return { ...event, ...notice, type }
}
