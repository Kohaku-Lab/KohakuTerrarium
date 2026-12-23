<template>
  <div class="h-full w-full flex overflow-hidden bg-warm-50 dark:bg-warm-950" data-test="touch-shell">
    <TouchList v-if="two" :page="list" class="shrink-0 w-[var(--kt-list-column)]"><TouchNav v-show="!keyboard.isOpen.value" :current="current" @go="go" /></TouchList>
    <div class="flex-1 min-w-0 flex flex-col overflow-hidden" data-test="touch-main">
      <TouchHeader v-if="main && !hasOwnHeader" v-show="!cramped" :title="title" :root="!!root || alone" @back="back" />
      <!-- A flex column: the page takes its height with `flex-1`. -->
      <div v-if="main || !two" class="flex-1 min-h-0 flex flex-col overflow-hidden"><TabContent /></div>
      <div v-else class="kt-v2 kt-v2-canvas flex-1 min-h-0 flex flex-col items-center justify-center gap-3 px-8 text-center" data-test="touch-none">
        <BrandMark class="w-14 h-14 rounded-full opacity-80" />
        <p class="m-0 text-[15px] leading-6 text-warm-600 dark:text-warm-400">{{ t("touch.lab.pick") }}</p>
      </div>
      <TouchNav v-if="root && !two" v-show="!keyboard.isOpen.value" :current="current" @go="go" />
      <div v-else-if="main?.kind !== 'attach'" class="shrink-0 h-[env(safe-area-inset-bottom)]" />
    </div>
    <WaitingSheet v-if="waiting.open.value" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, watch } from "vue"

import BrandMark from "@/components/shell/BrandMark.vue"
import TabContent from "@/components/shell/TabContent.vue"
import TouchHeader from "@/components/shell/touch/TouchHeader.vue"
import TouchList from "@/components/shell/touch/TouchList.vue"
import TouchNav from "@/components/shell/touch/TouchNav.vue"
import { rootOf } from "@/components/shell/touch/model/roots"
import { useColumns } from "@/components/shell/touch/useColumns"
import WaitingSheet from "@/components/shell/touch/waiting/WaitingSheet.vue"
import { useWaiting } from "@/components/shell/touch/waiting/useWaiting"
import { tabTitle } from "@/components/shell/tabs/tabTitle"
import { useUiVersion } from "@/components/session-v2/model/useUiVersion"
import { useSessionTitle } from "@/composables/useSessionTitle"
import { useShellKind } from "@/composables/useShellKind"
import { useSoftKeyboard } from "@/composables/useSoftKeyboard"
import { useTouchBack } from "@/nav/useTouchBack"
import { useTouchNav } from "@/nav/useTouchNav"
import { useTabsStore } from "@/stores/tabs"
import { useI18n } from "@/utils/i18n"

/**
 * The phone's shell: one page at a time under one header, the four main pages
 * in a bar at the bottom, and the sheet of everything that waits for the user.
 * A tablet has two columns: the sessions with that bar, and the page that is
 * open. The Lab and a session draw their own header.
 */
const UPRIGHT_MAX = 480
const LIST_WIDTH = "calc(320px + env(safe-area-inset-left, 0px))"

const tabs = useTabsStore()
const { t } = useI18n()
const { isV2 } = useUiVersion()
const keyboard = useSoftKeyboard()
const { width } = useShellKind()
const waiting = useWaiting()
const { back, alone } = useTouchBack()
const { two, main, list, current, go } = useColumns()

const root = computed(() => rootOf(tabs.activeId))
const SESSION_KINDS = ["attach", "inspector", "session-viewer"]
const sessionTitle = useSessionTitle({
  target: () => (SESSION_KINDS.includes(tabs.activeTab?.kind) ? tabs.activeTab.target : null),
  savedName: () => (tabs.activeTab?.kind === "session-viewer" ? tabs.activeTab.name : null),
  given: () => [tabs.activeTab?.config_name],
})
const title = computed(() => {
  if (root.value) return t(root.value.label)
  if (tabs.activeId === "graph") return t("touch.lab.graph")
  const tab = tabs.activeTab
  if (!tab) return "Kohaku Terrarium"
  if (!SESSION_KINDS.includes(tab.kind)) return tabTitle(tab, t)
  return sessionTitle.label.value || tabTitle({ ...tab, config_name: sessionTitle.name.value }, t)
})
const hasOwnHeader = computed(() => {
  const kind = tabs.activeTab?.kind
  return kind === "dashboard" || (kind === "attach" && isV2.value)
})
// A phone on its side has about 170 px left above the keyboard: all of it goes to the page.
const cramped = computed(() => keyboard.isOpen.value && width.value > UPRIGHT_MAX)

// Pages over the open one start beside the list, wherever they are in the document.
const setListWidth = (width) => document.documentElement.style.setProperty("--kt-list-column", width)
watch(two, (on) => setListWidth(on ? LIST_WIDTH : "0px"), { immediate: true })
onBeforeUnmount(() => setListWidth("0px"))

useTouchNav()
watch(
  () => tabs.activeId,
  () => (waiting.open.value = false),
)
</script>
