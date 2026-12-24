/** Delete a saved session after asking, with its pictures and other files when chosen. */

import { h } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { keepText, readTexts } from "@/features/canvas/waiting/waitingTexts"
import DeleteSessionQuestion from "@/features/history/list/deletion/DeleteSessionQuestion.vue"
import { dropDrafts } from "@/features/session/chat/drafts"
import { useSessionDeleteStore } from "@/features/shell/store/sessionDelete"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import "@/platform/i18n/deletionTexts"

/**
 * Resolves to whether the session kept as `name` was deleted, closes its tabs and takes it off the lists; says itself how it went.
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
    const done = await sessionAPI.delete(name, { artifacts })
    for (const key of Object.keys(readTexts(name))) keepText(name, key, null)
    dropDrafts(name)
    useTabsStore().closeDeleted(name)
    useSessionDeleteStore().completed = { name }
    ElMessage.success(outcome(t, done))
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
