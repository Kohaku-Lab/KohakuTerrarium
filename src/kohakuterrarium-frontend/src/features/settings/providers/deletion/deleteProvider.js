/** Delete a user's model provider after asking, with its presets when chosen. */

import { h } from "vue"
import { ElMessage, ElMessageBox, ElNotification } from "element-plus"

import DeleteProviderQuestion from "@/features/settings/providers/deletion/DeleteProviderQuestion.vue"
import { settingsAPI } from "@/platform/api/api"

// The settings that go away with a deleted preset; the others still name it.
const CLEARED = ["subagent", "child", "compact"]

/**
 * Resolves to whether the provider `name`, on the page called `title`, was deleted; says itself how it went.
 * Nothing is deleted when `stillHere()` is false once the question is answered.
 */
export async function deleteProvider(t, name, stillHere = () => true, title = name) {
  let presets = false
  const question = h(DeleteProviderQuestion, { name, title, onPresets: (all) => (presets = all) })
  try {
    await ElMessageBox.confirm(question, t("settings.providers.removeProvider"), {
      type: "warning",
      confirmButtonText: t("common.delete"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return false
  }
  if (!stillHere()) return false
  try {
    tell(t, title, await settingsAPI.deleteBackend(name, { presets }))
    return true
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || t("settings.provider.deleteFailed"))
    return false
  }
}

/** How it went; a list of settings to look after stays until it is closed. */
function tell(t, name, done) {
  const lines = outcome(t, done)
  const deleted = t("settings.provider.deleted", { name })
  if (!lines.length) return ElMessage.success(deleted)
  const uses = done.without_model?.length > 0
  ElNotification({
    type: uses ? "warning" : "success",
    title: deleted,
    message: h(
      "div",
      { class: "max-h-60 overflow-y-auto text-left break-words", "data-test": "provider-deleted" },
      lines.map((line) => h("p", { class: "m-0" }, line)),
    ),
    position: "bottom-right",
    duration: uses ? 0 : 6000,
  })
}

function outcome(t, done) {
  const { presets = [], kept_presets: kept = [], without_model: uses = [] } = done || {}
  const follows = uses.filter((use) => presets.length && CLEARED.includes(use.kind))
  const choose = uses.filter((use) => !follows.includes(use))
  const lines = []
  if (presets.length) lines.push(t("deleteProvider.deletedToo", { names: presets.join(", ") }))
  if (kept.length) lines.push(t("deleteProvider.waiting", { names: kept.join(", ") }))
  for (const [title, group] of [
    ["deleteProvider.choose", choose],
    ["deleteProvider.follows", follows],
  ])
    if (group.length)
      lines.push(t(title), ...group.map((use) => `· ${t(`deleteProvider.use.${use.kind}`, use)}`))
  return lines
}
