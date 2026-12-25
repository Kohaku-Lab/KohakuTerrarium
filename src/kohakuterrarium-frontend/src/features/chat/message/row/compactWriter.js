import { refusedInShort } from "@/features/chat/message/refused/refusal.js"

/** What the row says about its writer: a model by its name, without provider and variations. */
export function writerWords(t, row) {
  const by = shortName(row.writtenBy)
  if (!row.failedModel) return by && t("chat.row.compactBy", { model: by })
  const { model, error } = row.failedModel
  const words = { failed: shortName(model), error: refusedInShort(t, error), model: by }
  return t(by ? "chat.row.compactInstead" : "chat.row.compactModelFailed", words)
}

/** When and why it happened, of one in an idle time. */
export const idleWords = (t, row) => (row.because === "idle" ? t("chat.row.compactIdle") : "")

/** What went wrong with one that has no writer to blame. */
export const errorWords = (t, row) =>
  row.error && !row.failedModel ? refusedInShort(t, row.error) : ""

function shortName(id) {
  const base = String(id || "").split("@", 1)[0]
  return base.slice(base.indexOf("/") + 1)
}
