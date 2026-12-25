import { computed } from "vue"

import { useClusterStore } from "@/features/cluster/store/cluster"
import { useConversationsStore } from "@/features/shell/store/conversations"

/**
 * The machine an open session waits for: `{nodeId, since}` when it is away,
 * `{nodeId, silent: true}` when it does not answer, else null.
 * Also whether its creatures were removed while it is away, the session's saved
 * name and its open conversation, if any.
 * `getInstance` is the session as last read, `isGone` whether the server no
 * longer lists it as running, `getSaved` the name it is saved by where that is known.
 */
export function useSessionMachine(getTarget, getInstance, isGone, getSaved = () => "") {
  const cluster = useClusterStore()
  const conversations = useConversationsStore()
  const sessionName = computed(() => getInstance()?.id || getTarget())
  const savedRow = computed(() => {
    const names = [getSaved(), sessionName.value].filter(Boolean)
    const isIt = (row) =>
      names.includes(row.saved_name) || row.parts?.some((part) => names.includes(part.name))
    return conversations.rows.find(isIt) || null
  })
  const home = computed(() => getInstance()?.home_node || savedRow.value?.node_id || "")
  const machine = computed(() => {
    const away = cluster.awayOf(sessionName.value, isGone() ? home.value : "")
    if (away) return away
    return cluster.isSilent(home.value) ? { nodeId: home.value, silent: true } : null
  })
  const removed = computed(() => cluster.isRemoved(sessionName.value))
  return { machine, removed, sessionName, savedRow }
}
