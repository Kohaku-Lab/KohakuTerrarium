/** Delete one pearl after asking, with every version. */

import { h } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import DeletePearlQuestion from "@/features/canvas/deletion/DeletePearlQuestion.vue"
import "@/platform/i18n/deletionTexts"

/**
 * Ask, then call `remove`. Resolves to whether the pearl is gone; says itself how it went.
 * `session` is what the user knows its session by, unless it is on screen; `machine` the one it ran on last.
 */
export async function deletePearl(t, pearl, { session = "", machine = "", remove }) {
  const { title, creature, in_chat: inChat } = pearl
  try {
    await ElMessageBox.confirm(
      h(DeletePearlQuestion, { title, creature, session, inChat }),
      t("common.delete"),
      {
        type: "warning",
        confirmButtonText: t("common.delete"),
        cancelButtonText: t("common.cancel"),
      },
    )
  } catch {
    return false
  }
  try {
    await remove()
  } catch (error) {
    const { status, data } = error?.response || {}
    // Somebody deleted it, or its session, meanwhile.
    if (status === 404) return true
    if (status === 409 && machine) ElMessage.warning(t("pearl.delete.away", { machine }))
    else {
      const text = data?.detail || error?.message || String(error)
      ElMessage.error(t("pearl.delete.failed", { error: text }))
    }
    return false
  }
  ElMessage.success(t("pearl.delete.done"))
  return true
}
