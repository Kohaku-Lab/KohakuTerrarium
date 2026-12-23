<template>
  <div class="flex-1 overflow-hidden">
    <!--
      ``:key`` includes the tab id and its revision counter; bumping
      the revision via ``tabs.refreshTab(id)`` forces Vue to tear
      down + remount the active component, re-running setup hooks
      (re-fetch data) without closing the tab.
    -->
    <UnderDensityPlaceholder v-if="underDensity" :required="underDensity.required" :panel-label="underDensity.label" />
    <component :is="ActiveComp" v-else-if="ActiveComp && activeTab" :key="contentKey" :tab="activeTab" />
    <PlaceholderTab v-else-if="activeTab" :tab="activeTab" />
    <PlaceholderTab v-else :tab="null" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import UnderDensityPlaceholder from "@/features/shell/macro/UnderDensityPlaceholder.vue"
import PlaceholderTab from "@/features/shell/tabs/kinds/PlaceholderTab.vue"
import { useDensity, meetsDensity } from "@/platform/device/useDensity"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { tabKindRegistry } from "@/features/shell/tabs/store/tabKindRegistry"

// Optional ``groupId``: when set, this content renders the active tab
// of THAT tab-group (macro split layout). When omitted, it renders the
// global focused-group active tab (the touch shell). ``tab`` renders
// that tab instead, whatever is active.
const props = defineProps({
  groupId: { type: String, default: null },
  tab: { type: Object, default: null },
})

const tabs = useTabsStore()
const { density } = useDensity()

const activeTab = computed(() => props.tab || (props.groupId ? tabs.groupActiveTab(props.groupId) : tabs.activeTab))

const ActiveComp = computed(() => {
  const t = activeTab.value
  if (!t) return null
  return tabKindRegistry.get(t.kind)?.component ?? null
})

const contentKey = computed(() => {
  const t = activeTab.value
  if (!t) return "no-tab"
  return `${t.id}@${tabs.revisions[t.id] ?? 0}`
})

// `null` when the active tab is allowed at current density. Otherwise
// `{ required, label }` describing what to render in the placeholder.
const underDensity = computed(() => {
  const t = activeTab.value
  if (!t) return null
  const entry = tabKindRegistry.get(t.kind)
  if (!entry) return null
  const required = entry.minDensity ?? "compact"
  if (meetsDensity(density.value, required)) return null
  return { required, label: t.label || t.kind }
})
</script>
