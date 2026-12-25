<template>
  <div ref="pageEl" class="flex-1 overflow-hidden" role="tabpanel" :aria-label="title" data-region data-page>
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
import { computed, ref, watch } from "vue"

import { tabTitle } from "@/features/shell/tabs/kinds/tabTitle"
import { useSessionTitle } from "@/features/shell/store/useSessionTitle"
import { useI18n } from "@/platform/i18n/i18n"
import UnderDensityPlaceholder from "@/features/shell/macro/UnderDensityPlaceholder.vue"
import PlaceholderTab from "@/features/shell/tabs/kinds/PlaceholderTab.vue"
import { useDensity, meetsDensity } from "@/platform/device/useDensity"
import { enterOpened } from "@/platform/keyboard/focus/regions"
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

// What a screen reader calls the page when the focus comes to it.
const { t: words } = useI18n()
const SESSIONS = ["attach", "inspector", "session-viewer"]
const sessionTitle = useSessionTitle({
  target: () => (["attach", "inspector"].includes(activeTab.value?.kind) ? activeTab.value.target : null),
  savedName: () => (activeTab.value?.kind === "session-viewer" ? activeTab.value.name : null),
  given: () => [activeTab.value?.config_name],
})
const title = computed(() => {
  const tab = activeTab.value
  if (!tab) return null
  return SESSIONS.includes(tab.kind) ? sessionTitle.name.value : tabTitle(tab, words)
})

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

// A page that was opened by a key gets the focus.
const pageEl = ref(null)
watch(
  () => activeTab.value?.id,
  () => enterOpened(pageEl.value),
  { flush: "post" },
)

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
