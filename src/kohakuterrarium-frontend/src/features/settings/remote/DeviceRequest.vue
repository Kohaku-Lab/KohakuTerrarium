<template>
  <DeviceRequestDialog v-if="remote.self.at_computer && remote.status?.request && remote.status.request.id !== remote.postponed" :request="remote.status.request" />
  <AgentRequestDialog v-else-if="remote.self.at_computer && agent" :key="agent.id" :request="agent" />
</template>

<script setup>
import { computed, onBeforeUnmount } from "vue"

import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { lazyView } from "@/platform/pageVersion/lazyView"

/** Follows the switch while the app runs and asks about a device or an agent on whatever page is open at the computer. */
const remote = useRemoteAccessStore()

const DeviceRequestDialog = lazyView(() => import("@/features/settings/remote/DeviceRequestDialog.vue"), { prefetch: () => remote.self.can_manage && remote.self.at_computer })
const AgentRequestDialog = lazyView(() => import("@/features/settings/remote/agents/AgentRequestDialog.vue"))

/** One comes forward by itself only while the user expects it, or after they chose to answer. */
const agent = computed(() => {
  const agents = remote.status?.agents
  const waiting = agents?.requests ?? []
  const chosen = waiting.find((one) => one.id === remote.answering)
  return chosen || (agents?.seconds_expected ? waiting.find((one) => one.id !== remote.postponed) : null)
})

remote.start()
onBeforeUnmount(() => remote.stop())
</script>
