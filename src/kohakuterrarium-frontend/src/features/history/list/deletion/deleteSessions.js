/** Delete several saved sessions after one question, with their files when chosen. */

import { h } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import DeleteSeveralQuestion from "@/features/history/list/deletion/DeleteSeveralQuestion.vue"
import { removeSaved } from "@/features/history/list/deletion/removeSaved"
import { knownBy } from "@/features/history/list/historyRows"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import "@/platform/i18n/deletionTexts"

/**
 * Resolves to the `rows` that could not be deleted, or null when the user kept them all;
 * says itself how it went. `onStep` gets `{ done, total }` before each one.
 */
export async function deleteSessions(t, rows, onStep) {
  let artifacts = false
  const question = h(DeleteSeveralQuestion, {
    labels: rows.map(knownBy),
    running: rows.filter((row) => row.live).length,
    onArtifacts: (all) => (artifacts = all),
  })
  try {
    await ElMessageBox.confirm(question, t("common.delete"), {
      type: "warning",
      confirmButtonText: t("common.delete"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return null
  }
  const left = []
  let why = ""
  for (const [done, row] of rows.entries()) {
    onStep({ done, total: rows.length })
    try {
      await removeSaved(row.key, artifacts)
    } catch (err) {
      left.push(row)
      why ||= apiErrorDetail(err)
    }
  }
  const gone = rows.length - left.length
  if (gone) ElMessage.success(t("sessionDelete.severalDone", { n: gone }))
  if (left.length) {
    ElMessage.error(t("sessionDelete.severalLeft", { n: left.length, message: why }))
  }
  return left
}
