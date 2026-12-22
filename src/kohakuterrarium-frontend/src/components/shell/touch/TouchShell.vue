<template>
  <div class="h-full w-full flex flex-col overflow-hidden bg-warm-50 dark:bg-warm-950" data-test="touch-shell">
    <TouchHeader v-if="!hasOwnHeader" v-show="!cramped" :title="title" :root="!!root" @back="back" />
    <!-- A flex column: the page takes its height with `flex-1`. -->
    <div class="flex-1 min-h-0 flex flex-col overflow-hidden"><TabContent /></div>
    <TouchNav v-if="root" v-show="!keyboard.isOpen.value" />
    <div v-else-if="tabs.activeTab?.kind !== 'attach'" class="shrink-0 h-[env(safe-area-inset-bottom)]" />
    <WaitingSheet v-if="waiting.open.value" />
  </div>
</template>

<script setup>
import { computed, watch } from "vue"

import TabContent from "@/components/shell/TabContent.vue"
import TouchHeader from "@/components/shell/touch/TouchHeader.vue"
import TouchNav from "@/components/shell/touch/TouchNav.vue"
import { rootOf } from "@/components/shell/touch/model/roots"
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
 * The Lab and a session draw their own header.
 */
const UPRIGHT_MAX = 480

const tabs = useTabsStore()
const { t } = useI18n()
const { isV2 } = useUiVersion()
const keyboard = useSoftKeyboard()
const { width } = useShellKind()
const waiting = useWaiting()
const { back } = useTouchBack()

const root = computed(() => rootOf(tabs.activeId))
const SESSION_KINDS = ["attach", "inspector", "session-viewer"]
const sessionTitle = useSessionTitle({
  target: () => (SESSION_KINDS.includes(tabs.activeTab?.kind) ? tabs.activeTab.target : null),
  savedName: () => (tabs.activeTab?.kind === "session-viewer" ? tabs.activeTab.name : null),
})
const title = computed(() => {
  if (root.value) return t(root.value.label)
  if (tabs.activeId === "graph") return t("touch.lab.graph")
  return sessionTitle.label.value || (tabs.activeTab ? tabTitle(tabs.activeTab, t) : "Kohaku Terrarium")
})
const hasOwnHeader = computed(() => {
  const kind = tabs.activeTab?.kind
  return kind === "dashboard" || (kind === "attach" && isV2.value)
})
// A phone on its side has about 170 px left above the keyboard: all of it goes to the page.
const cramped = computed(() => keyboard.isOpen.value && width.value > UPRIGHT_MAX)

useTouchNav()
watch(
  () => tabs.activeId,
  () => (waiting.open.value = false),
)
</script>
