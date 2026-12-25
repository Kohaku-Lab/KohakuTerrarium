<template>
  <TouchShell v-if="isCompact" />
  <DesktopShell v-else />
</template>

<script setup>
import { onMounted, onBeforeUnmount } from "vue"

import { DesktopShell } from "@/features/shell/macro/lazyParts"
import { TouchShell } from "@/features/shell/touch/lazyParts"
import { startGems } from "@/features/gems/lazy"
import { useDensity } from "@/platform/device/useDensity"
import { followJoinedTabs } from "@/features/shell/tabs/kinds/session/followJoinedTabs"
import { useTabsStore } from "@/state/tabs/tabs"
import { useInstancesStore } from "@/state/sessions/instances"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useSessionMarksStore } from "@/state/sessions/saved/sessionMarks"
import { useClusterStore } from "@/state/machines/cluster"
import { useTabPersistence } from "@/state/tabs/useTabPersistence"
import { registerBuiltinTabKinds } from "@/features/shell/macro/registerBuiltins"

const tabs = useTabsStore()
const instances = useInstancesStore()
const conversations = useConversationsStore()
const marks = useSessionMarksStore()
const cluster = useClusterStore()
const { isCompact } = useDensity()

// Register tab-kind components — only the kinds wired up at the
// current phase. Phase 2 has none; Phase 3+ adds Inspector, Dashboard,
// AttachTab, etc. Calling this here is idempotent across HMR.
registerBuiltinTabKinds()

let stopGems = null
let stopCluster = null
const stopFollowing = followJoinedTabs()

// Hydrate from + persist to localStorage.
useTabPersistence()

onMounted(() => {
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
  marks.startPolling()
  stopGems = startGems()

  stopCluster = cluster.follow()
})

onBeforeUnmount(() => {
  stopFollowing()
  conversations.stopPolling()
  marks.stopPolling()
  stopGems?.()
  stopCluster?.()
})
</script>
