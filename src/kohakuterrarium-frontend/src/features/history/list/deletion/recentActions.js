/** What can be done with deleted sessions that can still come back; each says itself how it went. */

import { ElMessage, ElMessageBox } from "element-plus"

import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { inPageLanguage } from "@/platform/api/said"
import { useRecentlyDeletedStore } from "@/state/sessions/saved/recentlyDeleted"
import "@/platform/i18n/deletionTexts"

/** What a list calls the deleted session `one`. */
export const deletedName = (one) => one.title || one.config || one.name

/** Delete all of them for good after one question, which says what that frees; resolves to whether they are gone. */
export async function endAll(t) {
  const deleted = useRecentlyDeletedStore()
  const size = formatBytes(deleted.bytes)
  try {
    await ElMessageBox.confirm(
      t("recentlyDeleted.askEmpty", { size }),
      t("recentlyDeleted.empty"),
      {
        type: "warning",
        confirmButtonText: t("recentlyDeleted.end"),
        cancelButtonText: t("common.cancel"),
      },
    )
  } catch {
    return false
  }
  try {
    const held = await deleted.end(null)
    if (held.length) ElMessage.warning(t("recentlyDeleted.held", { names: held.join(", ") }))
    return !held.length
  } catch (err) {
    ElMessage.error(t("recentlyDeleted.failed", { message: apiErrorDetail(err) }))
    return false
  }
}

/** Bring the deletions `ids` back; resolves to whether all of them are. */
export async function bringBack(t, ids) {
  try {
    const { restored, failed } = await useRecentlyDeletedStore().restore(ids)
    const renamed = restored.filter((one) => one.was && one.was !== one.name)
    if (renamed.length) {
      // Links to the old name lead to somebody else now.
      const names = renamed.map((one) => `${deletedName(one)} → ${one.name}`).join(", ")
      const message = t("recentlyDeleted.backAs", { n: restored.length, names })
      ElMessage({ type: "warning", message, duration: 10_000, showClose: true })
    } else if (restored.length === 1) {
      ElMessage.success(t("recentlyDeleted.back", { name: deletedName(restored[0]) }))
    } else if (restored.length) {
      ElMessage.success(t("recentlyDeleted.backMany", { n: restored.length }))
    }
    if (failed.length) {
      const names = failed.map((one) => one.title).join(", ")
      const message = inPageLanguage(failed[0], "error")
      ElMessage.error(t("recentlyDeleted.notBack", { names, message }))
    }
    return !failed.length
  } catch (err) {
    ElMessage.error(t("recentlyDeleted.failed", { message: apiErrorDetail(err) }))
    return false
  }
}

/**
 * Delete the deletions `items` for good after one question; resolves to whether they are gone. `size` is
 * what they free, where that is why it is offered.
 */
export async function endForGood(t, items, size = 0) {
  const [first] = items
  let question = t("recentlyDeleted.askMany", { n: items.length })
  if (size) question = t("recentlyDeleted.askEmpty", { size: formatBytes(size) })
  else if (items.length === 1) question = t("recentlyDeleted.ask", { name: deletedName(first) })
  try {
    await ElMessageBox.confirm(question, t("recentlyDeleted.end"), {
      type: "warning",
      confirmButtonText: t("recentlyDeleted.end"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return false
  }
  try {
    const held = await useRecentlyDeletedStore().end(items.map((one) => one.id))
    if (!held.length) return true
    ElMessage.warning(t("recentlyDeleted.held", { names: held.join(", ") }))
  } catch (err) {
    ElMessage.error(t("recentlyDeleted.failed", { message: apiErrorDetail(err) }))
  }
  return false
}
