import { extractTextPreview } from "@/state/message/multimodal"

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
  for (const [name, cut] of CUT) {
    const whole = wholeOfCut(notice[name], event.content, ...cut)
    if (whole) shown[name] = whole
  }
  return shown
}

/** The text in the notices of earlier versions: how much of it they hold, and what follows. */
const CUT = [
  ["content_preview", [239, "…"]],
  ["content", [2000, ""]],
]

/** The text that an earlier version cut to `held`, out of what the model read; else "". */
function wholeOfCut(held, read, most, mark) {
  if (typeof held !== "string" || held.length < most) return ""
  // They counted whole signs, of which some take two places here.
  const signs = [...held]
  const begins = signs.slice(0, most).join("")
  const isCut = mark ? signs[most] === mark : signs.length === most
  if (!isCut) return ""
  const words = extractTextPreview(read, Infinity)
  const at = words.indexOf(begins)
  return at < 0 ? "" : words.slice(at)
}
