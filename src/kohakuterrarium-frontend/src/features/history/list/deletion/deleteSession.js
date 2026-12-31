/** Delete saved sessions after asking, with their pictures and other files when chosen. */

import { h } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { formatBytes } from "@/features/chat/composer/chatAttachments"
import DeleteSessionQuestion from "@/features/history/list/deletion/DeleteSessionQuestion.vue"
import { forgetSaved } from "@/features/history/list/deletion/forgetSaved"
import { bringBack, endForGood } from "@/features/history/list/deletion/recentActions"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { inPageLanguage } from "@/platform/api/said"
import { useNotificationsStore } from "@/state/attention/notifications"
import { useRecentlyDeletedStore } from "@/state/sessions/saved/recentlyDeleted"
import "@/platform/i18n/deletionTexts"

const UNDO_MS = 10_000

/** Ask before `sessions` are deleted; `{ artifacts, forGood }` as chosen, or null when they are to stay. */
async function ask(t, sessions) {
  let artifacts = false
  let forGood = false
  const question = h(DeleteSessionQuestion, {
    sessions,
    onArtifacts: (all) => (artifacts = all),
    onForGood: (now) => (forGood = now),
  })
  try {
    await ElMessageBox.confirm(question, t("common.delete"), {
      type: "warning",
      confirmButtonText: t("common.delete"),
      cancelButtonText: t("common.cancel"),
    })
    return forGood ? { artifacts: true, forGood } : { artifacts }
  } catch {
    return null
  }
}

/**
 * Say `text` of sessions that are deleted; the deletions `aside` can be taken back there, and on a disk
 * that is nearly full deleted for good, which `frees` so many bytes.
 */
function tellDeleted(t, text, aside, frees) {
  if (!aside.length) return ElMessage.success(text)
  void useRecentlyDeletedStore().load()
  const actions = [{ label: t("recentlyDeleted.restore"), run: () => bringBack(t, aside) }]
  if (frees) {
    const items = aside.map((id) => ({ id, title: text }))
    actions.push({ label: t("recentlyDeleted.end"), run: () => endForGood(t, items, frees) })
  }
  useNotificationsStore().push({
    level: frees ? "warn" : "ok",
    title: text,
    body: frees ? t("recentlyDeleted.stillTakes", { size: formatBytes(frees) }) : "",
    actions,
    timeoutMs: UNDO_MS,
  })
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
    await forgetSaved([name, ...(done.joined || [])], { comeBack: Boolean(done.aside) })
    tellDeleted(t, outcome(t, done, label), done.aside ? [done.aside] : [], done.frees)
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
    const aside = done.aside || []
    await forgetSaved([...done.deleted, ...(done.joined || [])], { comeBack: aside.length > 0 })
    if (done.deleted.length) tellDeleted(t, outcomeOfSeveral(t, done), aside, done.frees)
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
  if (done.artifacts === "kept" && !done.aside?.length) said.push(t("sessionDelete.several.kept"))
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

function outcome(t, done, label) {
  if (done?.aside) return t("sessions.deletedNamed", { name: label })
  const said = [t(done?.artifacts === "kept" ? "sessionDelete.deletedKept" : "sessions.deleted")]
  if (done?.desks_left) said[0] = t("sessionDelete.desksLeft")
  if (done?.node_waits) said.push(t("sessionDelete.machineWaits", { machine: done.node }))
  return said.join(" · ")
}
