import { CLOCK, dateText } from "@/platform/time/dateText.js"

/** The branch that a line about a machine that was away offers, if there are two. */
export function otherBranch({ note, currentBranch }) {
  if (note.kind !== "away" || note.here == null) return null
  const away = currentBranch !== note.there
  return { away, branch: away ? note.there : note.here }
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
  if (note.kind === "went_on") return t("chat.fileNote.wentOn", { session: note.session || "" })
  if (note.kind === "damaged") {
    return t(note.from_old ? "chat.fileNote.damagedWithOld" : "chat.fileNote.damaged")
  }
  if (note.kind === "cut_off") return t("node.turnCutOff")
  if (note.kind === "not_saved") return t("chat.fileNote.notSaved", { error: note.error || "" })
  const parts = []
  if (note.entries) parts.push(t("chat.fileNote.entries", { count: note.entries }))
  if (note.others) parts.push(t("chat.fileNote.others", { count: note.others }))
  if (note.conversation) parts.push(t("chat.fileNote.conversation"))
  return [t("chat.fileNote.unreadable"), ...parts.map((part) => `· ${part}`)].join("\n")
}
