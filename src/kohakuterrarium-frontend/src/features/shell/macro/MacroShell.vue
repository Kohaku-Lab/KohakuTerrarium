<template>
  <TouchShell v-if="isCompact" />
  <div v-else class="kt-macro-shell h-full flex flex-col overflow-hidden bg-[var(--color-bg)] dark:bg-warm-950">
    <PhoneLayoutReturn />
    <div class="flex-1 min-h-0 flex overflow-hidden">
      <RailPane />
      <StudioApp v-if="appMode === 'studio'" />
      <TabGroupContainer v-else />
    </div>
    <TabDragAvatar />
  </div>
</template>

<script setup>
import { onMounted, onBeforeUnmount } from "vue"

import PhoneLayoutReturn from "@/features/shell/macro/PhoneLayoutReturn.vue"
import RailPane from "@/features/shell/rail/RailPane.vue"
import TabGroupContainer from "@/features/shell/tabs/strip/TabGroupContainer.vue"
import TabDragAvatar from "@/features/shell/tabs/strip/TabDragAvatar.vue"
import { useAppMode } from "@/features/shell/rail/useAppMode"
import { StudioApp } from "@/features/shell/rail/useOpenStudio"
import { TouchShell } from "@/features/shell/touch/lazyParts"
import { startGemNotices } from "@/features/gems/lazy"
import { useDensity } from "@/platform/device/useDensity"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useTabPersistence } from "@/features/shell/tabs/store/useTabPersistence"
import { registerBuiltinTabKinds } from "@/features/shell/macro/registerBuiltins"

const tabs = useTabsStore()
const instances = useInstancesStore()
const conversations = useConversationsStore()
const cluster = useClusterStore()
const { isCompact } = useDensity()
const { appMode } = useAppMode()

// Register tab-kind components — only the kinds wired up at the
// current phase. Phase 2 has none; Phase 3+ adds Inspector, Dashboard,
// AttachTab, etc. Calling this here is idempotent across HMR.
registerBuiltinTabKinds()

let stopGemNotices = null

// Hydrate from + persist to localStorage.
useTabPersistence()

onMounted(async () => {
  // Default Dashboard tab is added by useTabPersistence after it
  // finishes hydrating from localStorage (so we know whether storage
  // had tabs first).

  // Live runtime state stays separate from the persisted conversation rail.
  if (typeof instances.startPolling === "function") {
    instances.startPolling()
  } else {
    instances.fetchAll()
  }
  conversations.startPolling()
  stopGemNotices = startGemNotices()

  // Cluster: hydrate mode + sites once, then poll only in lab-host
  // mode.  Standalone clients pay no polling cost.
  await cluster.hydrate()
  if (cluster.isCluster) cluster.startPolling()
})

onBeforeUnmount(() => {
  conversations.stopPolling()
  stopGemNotices?.()
  cluster.stopPolling()
})
</script>
