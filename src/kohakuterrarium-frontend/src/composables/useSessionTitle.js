import { computed } from "vue"

import { useConversationsStore } from "@/stores/conversations"
import { useProjectsStore } from "@/stores/projects"

export function useSessionTitle({ target = () => null, savedName = () => null }) {
  const conversations = useConversationsStore()
  const projects = useProjectsStore()
  const row = computed(() =>
    conversations.rows.find(
      (row) =>
        (target() && row.runtime_id === target()) ||
        (savedName() && row.saved_name === savedName()),
    ),
  )
  const name = computed(() => row.value?.saved_name || savedName())
  const label = computed(() => row.value?.title || "")
  const canRename = computed(() => Boolean(name.value))
  async function rename(text) {
    const saved = name.value
    if (!saved || !(await projects.renameSession(saved, text))) return false
  }
  return { label, canRename, rename }
}
