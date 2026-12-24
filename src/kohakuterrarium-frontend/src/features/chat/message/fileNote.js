/** Whether a row says that the session could not be saved, which holds only until it is. */
export const isSavingNote = (row) => row?.role === "file_note" && row.note?.kind === "not_saved"

/** The line of a note about the session's own file: what is missing, or where more lies. */
export function fileNoteText(t, note) {
  if (note.kind === "went_on") return t("chat.fileNote.wentOn", { session: note.session || "" })
  if (note.kind === "damaged") {
    return t(note.from_old ? "chat.fileNote.damagedWithOld" : "chat.fileNote.damaged")
  }
  if (note.kind === "not_saved") return t("chat.fileNote.notSaved", { error: note.error || "" })
  const parts = []
  if (note.entries) parts.push(t("chat.fileNote.entries", { count: note.entries }))
  if (note.others) parts.push(t("chat.fileNote.others", { count: note.others }))
  if (note.conversation) parts.push(t("chat.fileNote.conversation"))
  return [t("chat.fileNote.unreadable"), ...parts.map((part) => `· ${part}`)].join("\n")
}
