<template>
  <div class="h-full w-full flex overflow-hidden bg-warm-50 dark:bg-warm-950" data-test="touch-shell">
    <TouchList v-if="two" :page="list" :studio="studio" class="shrink-0 w-[var(--kt-list-column)]"><TouchNav v-show="!keyboard.isOpen.value" studio :current="current" @go="go" /></TouchList>
    <div ref="mainEl" class="flex-1 min-w-0 flex flex-col overflow-hidden" role="main" :aria-label="main || studio || !two ? title : null" data-test="touch-main">
      <TouchHeader v-if="main && !studio && !hasOwnHeader" v-show="!cramped" :title="title" :root="!!root || alone" @back="back" />
      <!-- A flex column: the page takes its height with `flex-1`. -->
      <StudioApp v-if="studio" data-region data-page />
      <div v-else-if="main || !two" class="flex-1 min-h-0 flex flex-col overflow-hidden"><TabContent /></div>
      <div v-else class="kt-v2 kt-v2-canvas flex-1 min-h-0 flex flex-col items-center justify-center gap-3 px-8 text-center" data-test="touch-none">
        <BrandMark class="w-14 h-14 rounded-full opacity-80" />
        <p class="m-0 text-[15px] leading-6 text-warm-600 dark:text-warm-400">{{ t("touch.lab.pick") }}</p>
      </div>
      <TouchNav v-if="root && !two" v-show="!keyboard.isOpen.value" :current="current" @go="go" />
      <div v-else-if="studio || main?.kind !== 'attach'" class="shrink-0 h-[env(safe-area-inset-bottom)]" />
    </div>
    <WaitingSheet v-if="waiting.open.value" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, provide, ref, watch } from "vue"

import BrandMark from "@/features/shell/macro/BrandMark.vue"
import { StudioApp } from "@/features/shell/rail/useOpenStudio"
import TabContent from "@/features/shell/tabs/strip/TabContent.vue"
import TouchHeader from "@/features/shell/touch/TouchHeader.vue"
import TouchList from "@/features/shell/touch/TouchList.vue"
import TouchNav from "@/features/shell/touch/TouchNav.vue"
import { HEADER_PILL } from "@/features/shell/touch/headerPill"
import { GO } from "@/features/shell/touch/inList"
import { STUDIO_ROOT, rootOf } from "@/features/shell/touch/model/roots"
import { useColumns } from "@/features/shell/touch/useColumns"
import WaitingPill from "@/features/shell/waiting/WaitingPill.vue"
import WaitingSheet from "@/features/shell/waiting/WaitingSheet.vue"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { tabTitle } from "@/features/shell/tabs/kinds/tabTitle"
import { useSessionTitle } from "@/features/shell/store/useSessionTitle"
import { useShellKind } from "@/platform/device/useShellKind"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"
import { useTouchBack } from "@/features/shell/touch/navigation/useTouchBack"
import { useTouchNav } from "@/features/shell/touch/navigation/useTouchNav"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { enterTapped } from "@/platform/keyboard/focus/regions"

/**
 * The phone's shell: one page at a time under one header, the main pages
 * in a bar at the bottom, and the sheet of everything that waits for the user.
 * A tablet has two columns: the sessions with that bar, and the page that is
 * open; or Studio in both. The Lab, a session and a pearl draw their own header.
 */
const UPRIGHT_MAX = 480
const LIST_WIDTH = "calc(320px + env(safe-area-inset-left, 0px))"

const tabs = useTabsStore()
const { t } = useI18n()
const keyboard = useSoftKeyboard()
const { width } = useShellKind()
const waiting = useWaiting()
const { back, alone } = useTouchBack()
const { two, studio, main, list, current, go } = useColumns()
provide(GO, go)
provide(HEADER_PILL, WaitingPill)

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
const hasOwnHeader = computed(() => ["dashboard", "attach", "pearl"].includes(tabs.activeTab?.kind))
// A phone on its side has about 170 px left above the keyboard: all of it goes to the page.
const cramped = computed(() => keyboard.isOpen.value && width.value > UPRIGHT_MAX)

// Pages over the open one start beside the list, wherever they are in the document.
const setListWidth = (width) => document.documentElement.style.setProperty("--kt-list-column", width)
watch(two, (on) => setListWidth(on ? LIST_WIDTH : "0px"), { immediate: true })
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
