/** The trigger whose notice tells that the server restarted. */
export const RESTARTED = "server_restart"

const NOTICES = {
  [RESTARTED]: "chat.row.serverRestarted",
  creatures_crash: "chat.row.processEnded",
  service_back: "chat.row.answerBrokeOff",
  call_cut: "chat.row.callCut",
  thought_cut: "chat.row.thoughtCut",
  call_lost: "chat.row.callLost",
  more_allowed: "chat.row.moreAllowed",
  screen_returned: "chat.row.screenReturned",
}

/** The text key of a notice that has a creature go on where it was, "" for any other trigger. */
export const goesOnKey = (triggerName) => NOTICES[triggerName] || ""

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
  const shown = { ...event, ...notice, type }
  const whole = wholeOfCut(notice.content_preview, event.content)
  return whole ? { ...shown, content_preview: whole } : shown
}

/** How much of a message the notices of earlier versions hold, before "…". */
const CUT_AFTER = 239

/** The message that an earlier version cut in its notice, out of what the model read; else "". */
function wholeOfCut(preview, read) {
  if (typeof preview !== "string" || typeof read !== "string") return ""
  const end = preview.indexOf("…")
  if (end < CUT_AFTER || [...preview.slice(0, end)].length !== CUT_AFTER) return ""
  const at = read.indexOf(preview.slice(0, end))
  return at < 0 ? "" : read.slice(at)
}
