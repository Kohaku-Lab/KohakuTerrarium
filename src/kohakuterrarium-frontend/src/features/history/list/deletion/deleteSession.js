/** Delete saved sessions after asking, with their pictures and other files when chosen. */

import { h } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import DeleteSessionQuestion from "@/features/history/list/deletion/DeleteSessionQuestion.vue"
import { forgetSaved } from "@/features/history/list/deletion/forgetSaved"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { inPageLanguage } from "@/platform/api/said"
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

const tellFailed = (t, err) =>
  ElMessage.error(t("sessions.deleteFailed", { message: apiErrorDetail(err) }))

/**
 * Resolves to whether the session kept as `name` was deleted, closes its tabs and takes it off the lists; says itself how it went.
 * `label` is what the row that was pressed calls it, `live` whether it runs.
 */
export async function deleteSession(t, { name, label = name, live = false }) {
  const chosen = await ask(t, [{ name, label, live }])
  if (!chosen) return false
  try {
    const done = await sessionAPI.delete(name, chosen)
    await forgetSaved([name, ...(done.joined || [])])
    ElMessage.success(outcome(t, done))
    return true
  } catch (err) {
    tellFailed(t, err)
    return false
  }
}

/**
 * Delete several `sessions` (`name`, `label`, `live`) after one question. Resolves to the names that are
 * still there, or null when nothing was done; `onStep` gets `{ done, total }` while it goes on, then null.
 */
export async function deleteSessions(t, sessions, onStep = () => {}) {
  if (sessions.length === 1) {
    return (await deleteSession(t, sessions[0])) ? [] : null
  }
  const chosen = await ask(t, sessions)
  if (!chosen) return null
  const total = sessions.length
  onStep({ done: 0, total })
  try {
    const done = await sessionAPI.deleteSeveral(
      sessions.map((one) => one.name),
      chosen,
      ({ done }) => onStep({ done: done || 0, total }),
    )
    await forgetSaved([...done.deleted, ...(done.joined || [])])
    if (done.deleted.length) ElMessage.success(outcomeOfSeveral(t, done))
    if (done.failed.length) ElMessage.error(failures(t, done.failed, sessions))
    return done.failed.map((one) => one.name)
  } catch (err) {
    tellFailed(t, err)
    return null
  } finally {
    onStep(null)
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
  return t("sessionDelete.several.failed", { names, message: inPageLanguage(failed[0], "error") })
}

function outcome(t, done) {
  const said = [t(done?.artifacts === "kept" ? "sessionDelete.deletedKept" : "sessions.deleted")]
  if (done?.desks_left) said[0] = t("sessionDelete.desksLeft")
  if (done?.node_waits) said.push(t("sessionDelete.machineWaits", { machine: done.node }))
  return said.join(" · ")
}
