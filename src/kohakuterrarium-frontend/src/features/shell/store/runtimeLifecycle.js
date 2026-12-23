import { useConversationsStore } from "@/features/shell/store/conversations"
import { useInstancesStore } from "@/features/shell/store/instances"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { sessionAPI } from "@/platform/api/api"

export async function stopRuntime(runtimeId) {
  const scope = getRuntimeScope()
  await sessionAPI.stopActive(runtimeId)
  if (scope !== getRuntimeScope()) {
    throw new Error("Runtime host changed while stopping")
  }

  const conversations = useConversationsStore()
  if (!conversations.markRuntimeStopped(runtimeId, scope)) {
    throw new Error("Runtime host changed while stopping")
  }
  useInstancesStore().markRuntimeStopped(runtimeId)
  void conversations.fetchAll({ force: true })
}
