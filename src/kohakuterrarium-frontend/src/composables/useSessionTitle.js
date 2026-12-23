import { computed } from "vue"

import { useConversationsStore } from "@/stores/conversations"
import { useProjectsStore } from "@/stores/projects"

export function useSessionTitle({ target = () => null, savedName = () => null }) {
  const conversations = useConversationsStore()
  const projects = useProjectsStore()
  // The session of a machine that is away is saved under the id it runs by.
  const away = computed(() =>
    conversations.rows.find((row) => target() && !row.runtime_id && row.saved_name === target()),
  )
  const row = computed(
    () =>
      conversations.rows.find(
        (row) =>
          (target() && row.runtime_id === target()) ||
          (savedName() && row.saved_name === savedName()),
      ) || away.value,
  )
  const name = computed(() => row.value?.saved_name || savedName())
  const label = computed(() => row.value?.title || away.value?.config_name || "")
  const canRename = computed(() => Boolean(name.value))
  async function rename(text) {
    const saved = name.value
    if (!saved || !(await projects.renameSession(saved, text))) return false
  }
  return { label, canRename, rename }
}
