/** Delete one pearl after asking, with every version. */

import { h } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import DeletePearlQuestion from "@/features/canvas/deletion/DeletePearlQuestion.vue"
import "@/platform/i18n/deletionTexts"

/**
 * Ask, then call `remove`. Resolves to whether the pearl is gone; says itself how it went.
 * `session` is what the user knows its session by, unless it is on screen.
 */
export async function deletePearl(t, pearl, { session = "", remove }) {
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
  let done
  try {
    done = await remove()
  } catch (error) {
    const { status, data } = error?.response || {}
    // Somebody deleted it, or its session, meanwhile.
    if (status === 404) return true
    const text = data?.detail || error?.message || String(error)
    ElMessage.error(t("pearl.delete.failed", { error: text }))
    return false
  }
  const said = [t("pearl.delete.done")]
  if (done?.node_waits) said.push(t("sessionDelete.machineWaits", { machine: done.node }))
  ElMessage.success(said.join(" · "))
  return true
}
