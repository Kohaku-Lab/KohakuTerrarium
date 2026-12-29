<template>
  <div class="h-full w-full flex overflow-hidden bg-warm-50 dark:bg-warm-950" data-test="touch-shell">
    <button v-if="listed" type="button" class="kt-skip kt-text-body" data-test="skip" @click="enterPage(mainEl)">{{ t("keys.skip") }}</button>
    <TouchList v-if="listed" :page="list" :studio="studio" :grip="byFinger ? null : split.grip.value" :dragging="split.dragging.value" class="shrink-0 w-[var(--kt-list-column)]"><TouchNav v-show="!keyboard.isOpen.value" :current="current" @go="go" /></TouchList>
    <div ref="mainEl" class="flex-1 min-w-0 flex flex-col overflow-hidden" role="main" :aria-label="main || studio || !two ? title : null" data-test="touch-main">
      <TouchHeader v-if="studio ? !two && !making : main && !hasOwnHeader" v-show="!cramped" :title="title" :root="studio || !!root || alone" @back="back" />
      <!-- A flex column: the page takes its height with `flex-1`. -->
      <StudioApp v-if="studio" data-region data-page />
      <div v-else-if="main || !two" class="flex-1 min-h-0 flex flex-col overflow-hidden"><TabContent /></div>
      <div v-else class="kt-v2 kt-v2-canvas flex-1 min-h-0 flex flex-col items-center justify-center gap-3 px-8 text-center" data-test="touch-none">
        <BrandMark :size="56" />
        <p class="m-0 text-[15px] leading-6 text-warm-600 dark:text-warm-400">{{ t("touch.lab.pick") }}</p>
      </div>
      <TouchNav v-if="!two && (studio ? !making : root)" v-show="!keyboard.isOpen.value" :current="current" @go="go" />
      <div v-else-if="!making && (studio || main?.kind !== 'attach')" class="shrink-0 h-[env(safe-area-inset-bottom)]" />
    </div>
    <WaitingSheet v-if="waiting.open.value" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, provide, ref, watch } from "vue"

import BrandMark from "@/design/marks/BrandMark.vue"
import { StudioApp } from "@/features/studio/app/useOpenStudio"
import TabContent from "@/features/shell/tabs/strip/TabContent.vue"
import TouchHeader from "@/features/phone/TouchHeader.vue"
import TouchList from "@/features/shell/touch/TouchList.vue"
import TouchNav from "@/features/shell/touch/TouchNav.vue"
import { HEADER_PILL } from "@/features/phone/headerPill"
import { GO, HAS_LIST } from "@/features/phone/inList"
import { useCramped } from "@/features/phone/useCramped"
import { STUDIO_ROOT, rootOf } from "@/features/shell/touch/roots"
import { useColumns } from "@/features/shell/touch/useColumns"
import WaitingPill from "@/features/waiting/WaitingPill.vue"
import WaitingSheet from "@/features/waiting/WaitingSheet.vue"
import { useWaiting } from "@/features/waiting/useWaiting"
import { tabTitle } from "@/features/shell/tabs/kinds/tabTitle"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"
import { useTouchBack } from "@/features/phone/useTouchBack"
import { useTouchNav } from "@/features/shell/touch/useTouchNav"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { enterPage, enterTapped } from "@/platform/keyboard/focus/regions"
import { useResizableWidth } from "@/design/split/useResizableWidth"
import { useShellKind } from "@/platform/device/useShellKind"

/**
 * The phone's shell: one page at a time under one header, the main pages
 * in a bar at the bottom, and the sheet of everything that waits for the user.
 * A tablet has two columns: the sessions with that bar, and the page that is
 * open; or Studio in both. What is open in Studio has the whole width on both, and like
 * the Lab, a session, a Gems and a pearl draws its own header and what stands at the bottom. A mouse
 * moves the edge between the columns.
 */
const LIST = { key: "kt.touch.list.width", min: 280, max: 560, initial: 320 }
const PAGE_MIN = 320

const tabs = useTabsStore()
const { t } = useI18n()
const keyboard = useSoftKeyboard()
const cramped = useCramped()
const waiting = useWaiting()
const { back, alone } = useTouchBack()
const { two, studio, making, main, list, current, go } = useColumns()
provide(GO, go)
provide(HEADER_PILL, WaitingPill)
provide(HAS_LIST, () => listed.value)

const root = computed(() => rootOf(tabs.activeId))
const SESSION_KINDS = ["attach", "inspector", "session-viewer"]
const sessionTitle = useSessionTitle({
  target: () => (SESSION_KINDS.includes(tabs.activeTab?.kind) ? tabs.activeTab.target : null),
  savedName: () => (tabs.activeTab?.kind === "session-viewer" ? tabs.activeTab.name : null),
  given: () => [tabs.activeTab?.config_name],
})
const title = computed(() => {
  if (studio.value) return t(STUDIO_ROOT.label)
  if (root.value) return t(root.value.label)
  if (tabs.activeId === "graph") return t("touch.lab.graph")
  const tab = tabs.activeTab
  if (!tab) return "Kohaku Terrarium"
  if (!SESSION_KINDS.includes(tab.kind)) return tabTitle(tab, t)
  return sessionTitle.label.value || tabTitle({ ...tab, config_name: sessionTitle.name.value }, t)
})
const hasOwnHeader = computed(() => ["dashboard", "attach", "pearl"].includes(tabs.activeTab?.kind) || tabs.activeId?.startsWith("gem:"))
const listed = computed(() => two.value && !making.value)

// Pages over the open one start beside the list, wherever they are in the document.
const setListWidth = (width) => document.documentElement.style.setProperty("--kt-list-column", width)
const { width: room, byFinger } = useShellKind()
const split = useResizableWidth(LIST)
const listWidth = computed(() => (listed.value ? `calc(${Math.min(split.width.value, Math.max(LIST.min, room.value - PAGE_MIN))}px + env(safe-area-inset-left, 0px) / var(--kt-zoom, 1))` : "0px"))
watch(listWidth, setListWidth, { immediate: true })
onBeforeUnmount(() => setListWidth("0px"))

useTouchNav()
watch(
  () => [tabs.activeId, studio.value].join(),
  () => (waiting.open.value = false),
)
// Whoever listens to the page goes on in the one that a tap opened.
const mainEl = ref(null)
watch(
  () => [tabs.activeId, studio.value].join(),
  () => enterTapped(mainEl.value),
  { flush: "post" },
)
</script>
