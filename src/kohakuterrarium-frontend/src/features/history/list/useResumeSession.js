import { ElMessage } from "element-plus"
import { ref } from "vue"

import { useClusterStore } from "@/state/machines/cluster"
import { resumeNode } from "@/state/sessions/saved/historyRows"
import { tellNotResumed } from "@/state/resume/notResumed"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useInstancesStore } from "@/state/sessions/instances"
import { useTabsStore } from "@/state/tabs/tabs"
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
        converting: row.converts ? { label: row.label } : undefined,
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
      tellNotResumed(t, err)
    } finally {
      resuming.value = ""
    }
  }

  return { resuming, resume }
}
