import { refusedInShort } from "./refusal.js"

/** What the row says about its writer: a model by its name, without provider and variations. */
export function writerWords(t, row) {
  const by = shortName(row.writtenBy)
  if (!row.failedModel) return by && t("chat.row.compactBy", { model: by })
  const { model, error } = row.failedModel
  const words = { failed: shortName(model), error: refusedInShort(t, error), model: by }
  return t(by ? "chat.row.compactInstead" : "chat.row.compactModelFailed", words)
}

function shortName(id) {
  const base = String(id || "").split("@", 1)[0]
  return base.slice(base.indexOf("/") + 1)
}
