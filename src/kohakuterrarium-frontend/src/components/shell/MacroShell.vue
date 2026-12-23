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

import PhoneLayoutReturn from "@/components/shell/PhoneLayoutReturn.vue"
import RailPane from "@/components/shell/RailPane.vue"
import TabGroupContainer from "@/components/shell/TabGroupContainer.vue"
import TabDragAvatar from "@/components/shell/TabDragAvatar.vue"
import { useAppMode } from "@/components/shell/rail/useAppMode"
import { StudioApp } from "@/components/shell/rail/useOpenStudio"
import { TouchShell } from "@/components/shell/touch/lazyParts"
import { startGemNotices } from "@/features/gems/lazy"
import { useDensity } from "@/composables/useDensity"
import { useTabsStore } from "@/stores/tabs"
import { useInstancesStore } from "@/stores/instances"
import { useConversationsStore } from "@/stores/conversations"
import { useClusterStore } from "@/stores/cluster"
import { useTabPersistence } from "@/composables/useTabPersistence"
import { registerBuiltinTabKinds } from "@/components/shell/registerBuiltins"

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
  // Migrate per-instance preset memory once. Idempotent.
  tabs.migrateLayoutPresetKeys()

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
