/** Compaction rows of a chat: which row an event belongs to, and what a row shows. */

// How the notes begin that KT puts behind a summary for the model.
const NOTES_BEGIN = "[Your memory at this point"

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

/** Who wrote the summary, and the model that could not; nothing when the event does not say. */
export function writerOf(event) {
  const name = event.llm_name || event.model || ""
  const failed = event.failed_model
  return { ...(name && { writtenBy: name }), ...(failed && { failedModel: failed }) }
}

/** What the row says about its writer: a model by its name, without provider and variations. */
export function writerWords(t, row) {
  const by = shortName(row.writtenBy)
  if (!row.failedModel) return by && t("chat.row.compactBy", { model: by })
  const { model, error } = row.failedModel
  const words = { failed: shortName(model), error: error || "", model: by }
  return t(by ? "chat.row.compactInstead" : "chat.row.compactModelFailed", words)
}

function shortName(id) {
  const base = String(id || "").split("@", 1)[0]
  return base.slice(base.indexOf("/") + 1)
}

/** The row that is still running, of `round` if there is one. */
export function runningRow(rows, round) {
  const running = rows.filter((row) => row.role === "compact" && row.status === "running")
  return running.findLast((row) => row.round === round) || running.at(-1) || null
}

/** The row a start or an end belongs to, or null for a new one. A skipped row keeps its place: the next try has the same round. */
export function rowFor(rows, round, status) {
  const open = runningRow(rows, round)
  if (status === "running") return open?.round === round ? open : null
  const same = (row) => row.role === "compact" && row.round === round && row.status !== "skipped"
  return open || (round ? rows.findLast(same) : null) || null
}
