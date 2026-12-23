import { computed } from "vue"

import { useClusterStore } from "@/features/cluster/store/cluster"
import { useConversationsStore } from "@/features/shell/store/conversations"

/**
 * The machine an open session waits for: `{nodeId, since}` when it is away,
 * `{nodeId, silent: true}` when it does not answer, else null.
 * Also whether its creatures were removed while it is away, the session's saved
 * name and its open conversation, if any.
 * `getInstance` is the session as last read, `isGone` whether the server no
 * longer lists it as running.
 */
export function useSessionMachine(getTarget, getInstance, isGone) {
  const cluster = useClusterStore()
  const conversations = useConversationsStore()
  const sessionName = computed(() => getInstance()?.id || getTarget())
  const savedRow = computed(
    () => conversations.rows.find((row) => row.saved_name === sessionName.value) || null,
  )
  const home = computed(() => getInstance()?.home_node || savedRow.value?.node_id || "")
  const machine = computed(() => {
    const away = cluster.awayOf(sessionName.value, isGone() ? home.value : "")
    if (away) return away
    return cluster.isSilent(home.value) ? { nodeId: home.value, silent: true } : null
  })
  const removed = computed(() => cluster.isRemoved(sessionName.value))
  return { machine, removed, sessionName, savedRow }
}
