/** Delete saved sessions after asking, with their pictures and other files when chosen. */

import { h } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { keepText, readTexts } from "@/features/canvas/waiting/waitingTexts"
import DeleteSessionQuestion from "@/features/history/list/deletion/DeleteSessionQuestion.vue"
import { dropDrafts } from "@/features/session/chat/drafts"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import "@/platform/i18n/deletionTexts"

/** Ask before `sessions` are deleted; `{ artifacts }` as chosen, or null when they are to stay. */
async function ask(t, sessions) {
  let artifacts = false
  const question = h(DeleteSessionQuestion, {
    sessions,
    onArtifacts: (all) => (artifacts = all),
  })
  try {
    await ElMessageBox.confirm(question, t("common.delete"), {
      type: "warning",
      confirmButtonText: t("common.delete"),
      cancelButtonText: t("common.cancel"),
    })
    return { artifacts }
  } catch {
    return null
  }
}

/** Drop what this window keeps of a session that is gone, and close its tabs. */
function forget(name) {
  for (const key of Object.keys(readTexts(name))) keepText(name, key, null)
  dropDrafts(name)
  useTabsStore().closeDeleted(name)
}

const tellFailed = (t, err) =>
  ElMessage.error(t("sessions.deleteFailed", { message: apiErrorDetail(err) }))

/**
 * Resolves to whether the session kept as `name` was deleted, and closes its tabs; says itself how it went.
 * `label` is what the row that was pressed calls it.
 */
export async function deleteSession(t, name, label = name) {
  const chosen = await ask(t, [{ name, label }])
  if (!chosen) return false
  try {
    const done = await sessionAPI.delete(name, chosen)
    forget(name)
    ElMessage.success(outcome(t, done))
    return true
  } catch (err) {
    tellFailed(t, err)
    return false
  }
}

/**
 * Delete several `sessions` (`name`, `label`, `live`) after one question. Resolves to the names that are
 * still there, or null when nothing was done; `onBusy` hears when it begins and ends.
 */
export async function deleteSessions(t, sessions, onBusy = () => {}) {
  if (sessions.length === 1) {
    return (await deleteSession(t, sessions[0].name, sessions[0].label)) ? [] : null
  }
  const chosen = await ask(t, sessions)
  if (!chosen) return null
  onBusy(true)
  try {
    const done = await sessionAPI.deleteSeveral(
      sessions.map((one) => one.name),
      chosen,
    )
    done.deleted.forEach(forget)
    if (done.deleted.length) ElMessage.success(outcomeOfSeveral(t, done))
    if (done.failed.length) ElMessage.error(failures(t, done.failed, sessions))
    return done.failed.map((one) => one.name)
  } catch (err) {
    tellFailed(t, err)
    return null
  } finally {
    onBusy(false)
  }
}

function outcomeOfSeveral(t, done) {
  const said = [t("sessionDelete.several.deleted", { n: done.deleted.length })]
  if (done.artifacts === "kept") said.push(t("sessionDelete.several.kept"))
  if (done.desks_left) said.push(t("sessionDelete.several.desksLeft"))
  if (done.node_waits) said.push(t("sessionDelete.several.machineWaits", { machine: done.node }))
  return said.join(" · ")
}

/** Which were not deleted; the reason of the first stands for all. */
function failures(t, failed, sessions) {
  const labels = failed.map(({ name }) => sessions.find((one) => one.name === name)?.label || name)
  const names = labels.slice(0, 3).join(", ") + (labels.length > 3 ? ", …" : "")
  return t("sessionDelete.several.failed", { names, message: failed[0].error })
}

function outcome(t, done) {
  const said = [t(done?.artifacts === "kept" ? "sessionDelete.deletedKept" : "sessions.deleted")]
  if (done?.desks_left) said[0] = t("sessionDelete.desksLeft")
  if (done?.node_waits) said.push(t("sessionDelete.machineWaits", { machine: done.node }))
  return said.join(" · ")
}
