import { computed } from "vue"

import { useConversationsStore } from "@/features/shell/store/conversations"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useProjectsStore } from "@/features/shell/store/projects"
import { firstSessionName } from "@/features/shell/store/sessionName"

/**
 * What a session is called: `label` is its own title, `name` what to show, which
 * is an id only when no list, nor `given` (names the caller knows), has a name.
 */
export function useSessionTitle({ target = () => null, savedName = () => null, given = () => [] }) {
  const conversations = useConversationsStore()
  const instances = useInstancesStore()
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
  const saved = computed(() => row.value?.saved_name || savedName())
  const label = computed(() => row.value?.title || away.value?.config_name || "")
  const running = computed(() => instances.list.find((item) => target() && item.id === target()))
  const shown = computed(
    () =>
      firstSessionName(
        [label.value, running.value?.config_name, ...given(), row.value?.config_name],
        target(),
      ) ||
      target() ||
      savedName() ||
      "",
  )
  const canRename = computed(() => Boolean(saved.value))
  /** The Gem or outside agent that lives in it. */
  const keptBy = computed(() => row.value?.kept_by || null)
  async function rename(text) {
    if (!saved.value || !(await projects.renameSession(saved.value, text))) return false
  }
  return { label, name: shown, keptBy, canRename, rename }
}
