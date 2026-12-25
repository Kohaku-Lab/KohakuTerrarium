/**
 * The runtime scope (session + focused creature) a contribution is mounted in.
 *
 * Matches the module panels' routing: the session is the instance's
 * ``graph_id`` (or id); the creature is the focused chat tab, or the only
 * creature of a solo session. Outside a session both are empty. `away` is the
 * machine of that creature while it is not connected, or "".
 */

import { computed } from "vue"

import { injectScope } from "@/platform/scope/useScope"
import { chatStoreOf, loadChatStores } from "@/features/chat/store/chatStores"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { useInstancesStore } from "@/features/shell/store/instances"

export function useOwnerScope() {
  const scope = injectScope()
  if (!scope) return computed(() => ({ sessionId: "", creatureId: "", away: "" }))
  const instances = useInstancesStore()
  void loadChatStores().catch(() => {})
  return computed(() => {
    const chat = chatStoreOf(scope)
    const match = (it) => it && (it.id === scope || it.graph_id === scope)
    const instance = match(instances.current)
      ? instances.current
      : instances.list.find(match) || null
    const creatures = instance?.creatures || []
    const creatureId = chat?.terrariumTarget || (creatures.length === 1 ? creatures[0].name : "")
    return {
      sessionId: instance?.graph_id || instance?.id || scope,
      creatureId: creatureId || "",
      away: chat?.machineAwayAt?.(tabKeyFor(creatureId, chat._rootSourceName)) || "",
    }
  })
}
