import { CLOCK, dateText } from "@/platform/time/dateText.js"

// Rows after which a question is no longer the last thing said.
const SAID = new Set(["user", "assistant", "trigger", "wire_inbound", "error", "clear"])

/** The branch that a line about a machine that was away offers, if there are two. */
export function otherBranch({ note, currentBranch }) {
  if (note.kind !== "away" || note.here == null) return null
  const away = currentBranch !== note.there
  return { away, branch: away ? note.there : note.here }
}

const isOpenQuestion = (note) => note?.kind === "answering"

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

function awayText(t, note) {
  const [since, until] = clockTimes([note.since, note.until])
  const time = since === until ? since : `${since} – ${until}`
  return t("chat.fileNote.away", { machine: note.machine, time, count: note.messages })
}

/** Whether a row says that the session could not be saved, which holds only until it is. */
export const isSavingNote = (row) => row?.role === "file_note" && row.note?.kind === "not_saved"

/** The line of a note about the session: what its file lacks, or what happened elsewhere. */
export function fileNoteText(t, note) {
  if (note.kind === "away") return awayText(t, note)
  if (isOpenQuestion(note)) {
    const cut = t("chat.fileNote.answering", { machine: note.machine })
    return note.waits ? `${cut} ${t("chat.fileNote.answerWaits")}` : cut
  }
  if (note.kind === "goes_on_here") return t("chat.fileNote.goesOnHere", { machine: note.machine })
  if (note.kind === "went_on") return t("chat.fileNote.wentOn", { session: note.session || "" })
  if (note.kind === "damaged") {
    return t(note.from_old ? "chat.fileNote.damagedWithOld" : "chat.fileNote.damaged")
  }
  if (note.kind === "cut_off") return t("node.turnCutOff")
  if (note.kind === "new_conversation") {
    return t(note.elsewhere ? "chat.fileNote.newElsewhere" : "chat.fileNote.newConversation")
  }
  if (note.kind === "not_saved") return t("chat.fileNote.notSaved", { error: note.error || "" })
  const parts = []
  if (note.entries) parts.push(t("chat.fileNote.entries", { count: note.entries }))
  if (note.others) parts.push(t("chat.fileNote.others", { count: note.others }))
  if (note.conversation) parts.push(t("chat.fileNote.conversation"))
  return [t("chat.fileNote.unreadable"), ...parts.map((part) => `· ${part}`)].join("\n")
}
