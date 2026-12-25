/** Compaction rows of a chat: which row an event belongs to, and what a row shows. */

// How the notes begin that KT puts behind a summary for the model.
const NOTES_BEGIN = "[Your memory at this point"

// The heading and the line KT writes over the user's messages behind a summary.
const WORDS_BEGIN = /^### What The User Wrote\n[^\n]*$/m

// Reasons of the server that say the same to a reader.
const REASONS = {
  too_short: "nothing",
  nothing_to_compact: "nothing",
  plugin_veto: "plugin",
  summary_failed: "failed",
  conversation_replaced: "changed",
  conversation_changed: "changed",
  sealed: "closing",
  cancelled: "cancelled",
  aborted: "cancelled",
  error: "error",
}

export const SKIP_REASONS = [...new Set(Object.values(REASONS))]

/** Why a compaction was skipped, in words; a reason KT does not know as it is. */
export function skippedReason(t, reason) {
  return REASONS[reason] ? t(`chat.compactSkip.${REASONS[reason]}`) : reason || ""
}

/** The summary and whether the notes of the memory stood behind it; `notes_chars` counts code points. */
export function readSummary(event) {
  const text = event.summary || event.summary_text || ""
  const added = event.notes_chars || 0
  if (added <= 0) return { summary: text, withMemory: false }
  const points = [...text]
  const notes = points.slice(-added).join("").trimStart()
  if (!notes.startsWith(NOTES_BEGIN)) return { summary: text, withMemory: false }
  return { summary: points.slice(0, -added).join(""), withMemory: true }
}

/** The summary as a reader sees it: what KT wrote into it for the model stands in the reader's language. */
export const summaryToRead = (t, summary) =>
  summary.replace(WORDS_BEGIN, () => `### ${t("chat.row.youWrote")}\n${t("chat.row.youWroteNote")}`)

/** Who wrote the summary, and the model that could not; nothing when the event does not say. */
export function writerOf(event) {
  const name = event.llm_name || event.model || ""
  const failed = event.failed_model
  return { ...(name && { writtenBy: name }), ...(failed && { failedModel: failed }) }
}

/** What made KT compact, when nobody asked for it and it was not full, and the error that ended it. */
export function whyOf(event) {
  const { because, error } = event
  return { ...(because && { because }), ...(error && { error }) }
}

/** The row that is still running, of `round` if there is one. */
export function runningRow(rows, round) {
  const running = rows.filter((row) => row.role === "compact" && row.status === "running")
  return running.findLast((row) => row.round === round) || running.at(-1) || null
}

/** Note on the events of a creature that compacts nothing now that no start of them runs. */
export function noneRuns(events) {
  for (const event of events) if (event?.type === "compact_start") event.over = true
}

/** End the rows whose compaction went away without a word, as when KT was killed. */
export function endLeftOpen(rows) {
  for (const row of rows) {
    if (row.role !== "compact" || !row.over || row.status !== "running") continue
    Object.assign(row, { status: "skipped", reason: "cancelled" })
  }
}

/** The row a start or an end belongs to, or null for a new one. A skipped row keeps its place: the next try has the same round. */
export function rowFor(rows, round, status) {
  const open = runningRow(rows, round)
  if (status === "running") return open?.round === round ? open : null
  const same = (row) => row.role === "compact" && row.round === round && row.status !== "skipped"
  return open || (round ? rows.findLast(same) : null) || null
}
