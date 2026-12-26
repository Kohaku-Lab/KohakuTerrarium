/** What the page says about packages that were installed, updated or removed. */

import { ElMessage, ElMessageBox } from "element-plus"

import { saidOfUpdate } from "@/features/chat/message/refused/refusedTool.js"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { inPageLanguage } from "@/platform/api/said"

const box = (t, text, title) =>
  ElMessageBox.alert(text, title, {
    closeOnPressEscape: true,
    closeOnClickModal: true,
    confirmButtonText: t("library.close"),
    customStyle: { whiteSpace: "pre-line", overflowWrap: "anywhere" },
  }).catch(() => {})

/** Says that something worked: a line that goes by, or a box when there are `notes`. */
export function tellDone(t, done, notes = []) {
  if (!notes.length) return ElMessage.success(done)
  return box(t, notes.map((note) => inPageLanguage(note, "text")).join("\n\n"), done)
}

/** What became of the update of the package `name`. */
export function tellUpdated(t, name, answer) {
  if (answer?.status === "newest") return ElMessage.info(t("library.update.newest", { name }))
  if (answer?.status === "skipped") return ElMessage.info(t("library.update.none", { name }))
  const done = answer?.complete === false ? "library.update.incomplete" : "library.update.done"
  return tellDone(t, t(done, { name }), answer?.notes)
}

/** Why an update did not work. */
export function tellFailed(t, err) {
  const message = saidOfUpdate(t, apiErrorDetail(err))
  ElMessage.error({ message, customClass: "whitespace-pre-line" })
}

/** What became of the update of all packages, a line for each. */
export function tellUpdatedAll(t, { lines = [], updated = 0, skipped = 0 }) {
  const text = lines.map((line) => saidOfUpdate(t, inPageLanguage(line, "text"))).join("\n")
  const title = t("library.updateAll.result", { updated, skipped })
  return box(t, text || t("library.updateAll.nothing"), title)
}
