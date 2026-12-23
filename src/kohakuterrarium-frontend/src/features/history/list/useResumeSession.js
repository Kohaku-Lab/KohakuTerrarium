import { ElMessage } from "element-plus"
import { ref } from "vue"

import { useClusterStore } from "@/features/cluster/store/cluster"
import { resumeNode } from "@/features/history/list/historyRows"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Bring a saved session back and open it; one that runs is only opened.
 * `row` is a `historyRow` with the running conversation as `live`. It resumes
 * on `onNode`, else where it last ran. `resuming` is the key of the one under way.
 */
export function useResumeSession() {
  const { t } = useI18n()
  const tabs = useTabsStore()
  const conversations = useConversationsStore()
  const instances = useInstancesStore()
  const resuming = ref("")

  async function resume(row, { attachMode = "chat", onNode = "" } = {}) {
    if (resuming.value) return
    resuming.value = row.key
    try {
      if (row.live) {
        await conversations.openSurface(row.live, "chat")
        if (attachMode === "both") await conversations.openSurface(row.live, "inspector")
        return
      }
      const id = await tabs.createSession({
        kind: "resume",
        sessionName: row.key,
        attachMode,
        onNode: resumeNode(
          { node_id: row.node, parts: row.parts },
          onNode,
          useClusterStore().connected,
        ),
      })
      if (id) {
        await instances.fetchAll()
        ElMessage.success(t("sessions.resumed", { name: row.label }))
      }
    } catch (err) {
      ElMessage.error(t("sessions.resumeFailed", { message: apiErrorDetail(err) }))
    } finally {
      resuming.value = ""
    }
  }

  return { resuming, resume }
}
