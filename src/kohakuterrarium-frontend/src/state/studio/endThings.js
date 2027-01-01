/** The question before what Studio deleted is gone for good. */

import { ElMessage, ElMessageBox } from "element-plus"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useDeletedThingsStore } from "@/state/studio/deletedThings"
import "@/platform/i18n/deletionTexts"

/** Whether the user says yes to `text`, on a button that says `button`. */
export async function confirmed(text, button, t) {
  try {
    await ElMessageBox.confirm(text, button, {
      type: "warning",
      confirmButtonText: button,
      cancelButtonText: t("common.cancel"),
    })
    return true
  } catch {
    return false
  }
}

/** Delete `items` of the list for good after one question, or all with null, which take `size`. */
export async function endThings(t, items, size = "") {
  const question = items
    ? t("recentlyDeleted.ask", { name: items[0].title })
    : t("recentlyDeleted.askEmpty", { size })
  if (!(await confirmed(question, t("recentlyDeleted.end"), t))) return
  try {
    const held = await useDeletedThingsStore().end(items && items.map((one) => one.id))
    if (held.length) ElMessage.warning(t("recentlyDeleted.held", { names: held.join(", ") }))
  } catch (err) {
    ElMessage.error(t("recentlyDeleted.failed", { message: apiErrorDetail(err) }))
  }
}
