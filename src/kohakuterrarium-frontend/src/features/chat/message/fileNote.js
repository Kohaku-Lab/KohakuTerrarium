import { CLOCK, dateText } from "@/platform/time/dateText.js"

// Rows after which a question is no longer the last thing said.
const SAID = new Set(["user", "assistant", "trigger", "wire_inbound", "error", "clear"])

/** The branch that a line about a machine that was away offers, if there are two. */
export function otherBranch({ note, currentBranch }) {
  if (note.kind !== "away" || note.here == null) return null
  const away = currentBranch !== note.there
  return { away, branch: away ? note.there : note.here }
}

/** Whether the note is about a question that is still open. */
export const isOpenQuestion = (note) => note?.kind === "answering"

/** Whether the question that the line ``rows[at]`` is about is not the last thing said. */
export function isSettled(rows, at) {
  if (!isOpenQuestion(rows?.[at]?.note)) return false
  return rows.slice(at + 1).some((row) => SAID.has(row.role))
}

/** Whether the replayed ``note`` still has its question on screen and no answer from away. */
export function questionIsShown(note, events, branchSelection) {
  if (!isOpenQuestion(note)) return true
  if ((branchSelection.get(note.turn) ?? note.branch) !== note.branch) return false
  return !events.some((one) => one.event_id > note.event_id && one.kind === "away")
}

/** Times of day, each with its date where that is not the one before or today. */
function clockTimes(times) {
  let day = new Date().toDateString()
  return times.map((ts) => {
    const date = new Date(ts * 1000)
    const other = date.toDateString() !== day
    day = date.toDateString()
    return dateText(date, other ? { month: "short", day: "numeric", ...CLOCK } : CLOCK)
  })
}

/** The line about a machine that went on alone. */
export function awayText(t, note) {
  const [since, until] = clockTimes([note.since, note.until])
  const time = since === until ? since : `${since} – ${until}`
  return t("chat.fileNote.away", { machine: note.machine, time, count: note.messages })
}

/** Whether a row says that the session could not be saved, which holds only until it is. */
export const isSavingNote = (row) => row?.role === "file_note" && row.note?.kind === "not_saved"
