<template>
  <div class="kt-tap relative h-8 [@media(pointer:coarse)]:h-11 flex items-center bg-[var(--kt-shell-strip)] dark:bg-warm-900 border-b border-warm-200 dark:border-warm-700" data-region :data-tab-strip="groupId">
    <div ref="stripEl" role="tablist" :aria-label="i18n.t('keys.tabs')" class="relative flex items-center overflow-x-auto [@media(pointer:coarse)]:overflow-y-hidden h-8 [@media(pointer:coarse)]:h-11 flex-1 min-w-0">
      <TabItem v-for="t in stripTabs" :key="t.id" :tab="t" :active="t.id === activeId" :group-id="groupId" :shift="shiftOf(t.id)" :dragging="draggingId === t.id" @activate="tabs.activateTab(t.id)" @close="tabs.closeTab(t.id)" />
    </div>
    <button class="w-8 h-8 flex items-center justify-center text-warm-600 dark:text-warm-400 hover:text-warm-700 dark:hover:text-warm-200 hover:bg-warm-200/50 dark:hover:bg-warm-800/50 shrink-0" :title="i18n.t('newTab.menu')" aria-haspopup="menu" :aria-expanded="menuOpen" data-test="new-tab" @click="openMenu">
      <span class="i-carbon-add kt-text-body" />
    </button>
    <NewTabMenu v-if="menuOpen" :group-id="groupId" @close="menuOpen = false" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import TabItem from "@/features/shell/tabs/strip/TabItem.vue"
import NewTabMenu from "@/features/shell/tabs/strip/NewTabMenu.vue"
import { stripCollapsedShifts, stripTabShifts } from "@/features/shell/tabs/strip/tabStripLayout"
import { useSplitDrag } from "@/features/shell/tabs/strip/useSplitDrag"
import { useTabsStore } from "@/state/tabs/tabs"
import { ownPx } from "@/platform/device/pageZoom"
import { useI18n } from "@/platform/i18n/i18n"

// Optional ``groupId``: when set, the strip shows only that group's
// tabs and reorders within it. When omitted, it operates on the global
// flat view (legacy / single-group callers).
const props = defineProps({
  groupId: { type: String, default: null },
})

const i18n = useI18n()
const tabs = useTabsStore()
const menuOpen = ref(false)
const stripEl = ref(null)
const drag = useSplitDrag()

const stripTabs = computed(() => (props.groupId ? tabs.tabsInGroup(props.groupId) : tabs.tabs))
const activeId = computed(() => (props.groupId ? (tabs.tabGroups[props.groupId]?.activeId ?? null) : tabs.activeId))

const layout = computed(() => {
  const hover = drag.stripHover.value
  if (hover && hover.groupId === props.groupId) {
    return stripTabShifts(hover.items, hover.index, hover.draggedId, hover.width)
  }
  const active = drag.dragging.value
  if (active && active.srcGroupId === props.groupId) {
    const width = ownPx(drag.avatar.value?.width ?? 0)
    const ids = stripTabs.value.map((t) => t.id)
    return { shifts: stripCollapsedShifts(ids, active.tab, width), dragged: null }
  }
  return null
})
const draggingId = computed(() => (drag.dragging.value?.srcGroupId === props.groupId ? drag.dragging.value.tab : null))

function shiftOf(id) {
  const current = layout.value
  if (!current) return 0
  if (current.dragged && current.dragged.id === id) return current.dragged.translateX
  return current.shifts[id] ?? 0
}

function measureStrip() {
  return [...stripEl.value.querySelectorAll("[data-tab-id]")].map((el) => ({
    id: el.dataset.tabId,
    left: el.offsetLeft,
    width: el.offsetWidth,
  }))
}

function stripRow() {
  const root = stripEl.value
  const rect = root.getBoundingClientRect()
  return {
    left: rect.left,
    right: rect.right,
    top: rect.top,
    height: rect.height,
    scrollLeft: root.scrollLeft,
  }
}

function openMenu() {
  // New tabs land in this group — focus it before the menu opens.
  if (props.groupId) tabs.setFocusedGroup(props.groupId)
  menuOpen.value = !menuOpen.value
}

let unregisterStrip = null
function syncStripRegistration(groupId) {
  unregisterStrip?.()
  unregisterStrip = groupId ? drag.registerStrip(groupId, measureStrip, stripRow) : null
}
onMounted(() => syncStripRegistration(props.groupId))
watch(
  activeId,
  (id) => {
    const tab = [...(stripEl.value?.children || [])].find((el) => el.dataset.tabId === id)
    tab?.scrollIntoView?.({ block: "nearest", inline: "nearest" })
  },
  { immediate: true, flush: "post" },
)
watch(() => props.groupId, syncStripRegistration)
onBeforeUnmount(() => unregisterStrip?.())
</script>
