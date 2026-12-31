/** What can be done with deleted sessions that can still come back; each says itself how it went. */

import { ElMessage, ElMessageBox } from "element-plus"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { inPageLanguage } from "@/platform/api/said"
import { useRecentlyDeletedStore } from "@/state/sessions/saved/recentlyDeleted"
import "@/platform/i18n/deletionTexts"

/** What a list calls the deleted session `one`. */
export const deletedName = (one) => one.title || one.config || one.name

/** Bring the deletions `ids` back; resolves to whether all of them are. */
export async function bringBack(t, ids) {
  try {
    const { restored, failed } = await useRecentlyDeletedStore().restore(ids)
    if (restored.length === 1) {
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

/** Delete the deletions `items` for good after one question; resolves to whether they are gone. */
export async function endForGood(t, items) {
  const [first] = items
  const question =
    items.length === 1
      ? t("recentlyDeleted.ask", { name: deletedName(first) })
      : t("recentlyDeleted.askMany", { n: items.length })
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
