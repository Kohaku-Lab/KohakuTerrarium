/** Delete a saved session after asking, with its pictures and other files when chosen. */

import { h } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import DeleteSessionQuestion from "@/features/history/list/deletion/DeleteSessionQuestion.vue"
import { sessionAPI } from "@/platform/api/api"
import "@/platform/i18n/deletionTexts"

/**
 * Resolves to whether the session kept as `name` was deleted; says itself how it went.
 * `label` is what the row that was pressed calls it.
 */
export async function deleteSession(t, name, label = name) {
  let artifacts = false
  const question = h(DeleteSessionQuestion, {
    name,
    label,
    onArtifacts: (all) => (artifacts = all),
  })
  try {
    await ElMessageBox.confirm(question, t("common.delete"), {
      type: "warning",
      confirmButtonText: t("common.delete"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return false
  }
  try {
    ElMessage.success(outcome(t, await sessionAPI.delete(name, { artifacts })))
    return true
  } catch (err) {
    const message = err?.response?.data?.detail || err?.message || String(err)
    ElMessage.error(t("sessions.deleteFailed", { message }))
    return false
  }
}

function outcome(t, done) {
  const said = [t(done?.artifacts === "kept" ? "sessionDelete.deletedKept" : "sessions.deleted")]
  if (done?.desks_left) said[0] = t("sessionDelete.desksLeft")
  if (done?.node_waits) said.push(t("sessionDelete.machineWaits", { machine: done.node }))
  return said.join(" · ")
}
