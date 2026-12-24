<template>
  <div class="flex flex-col gap-0.5 py-1">
    <button type="button" class="ml-3 mb-1.5 h-8 rounded-lg bg-iolite text-white hover:bg-iolite-shadow flex items-center justify-center gap-1.5 kt-text-body font-medium" data-test="rail-new-session" data-control="session.new" @click="newOpen = true"><span class="i-carbon-add-large" />{{ t("lab.new.title") }}</button>
    <EarlyRows />
    <button v-for="item in items" :key="item.id" type="button" class="flex items-center gap-2 px-3 py-1.5 kt-text-body text-left transition-colors" :aria-current="isActive(item) ? 'page' : undefined" :class="isActive(item) ? 'text-warm-800 dark:text-warm-200 bg-warm-300/50 dark:bg-warm-700/50 font-medium' : 'text-warm-600 dark:text-warm-400 hover:bg-warm-300/50 dark:hover:bg-warm-700/50 hover:text-warm-800 dark:hover:text-warm-200'" :data-test="`rail-nav-${item.id}`" @click="go(item)">
      <span :class="item.icon" class="kt-text-body shrink-0" />
      <span>{{ item.label }}</span>
    </button>
    <!-- Last, so that it moves nothing when it comes and goes. -->
    <button v-if="open || isActive(WAITING)" type="button" class="flex items-center gap-2 px-3 py-1.5 kt-text-body text-left transition-colors" :aria-current="isActive(WAITING) ? 'page' : undefined" :class="isActive(WAITING) ? 'text-warm-800 dark:text-warm-200 bg-warm-300/50 dark:bg-warm-700/50 font-medium' : 'text-warm-600 dark:text-warm-400 hover:bg-warm-300/50 dark:hover:bg-warm-700/50 hover:text-warm-800 dark:hover:text-warm-200'" data-test="rail-nav-waiting" @click="go(WAITING)">
      <span class="kt-text-body shrink-0 i-carbon-help" :class="held ? 'text-amber' : ''" />
      <span class="flex-1 min-w-0 truncate">{{ t("question.list") }}</span>
      <span v-if="open" class="kt-text-caption font-medium tabular-nums" :class="held ? 'text-amber-shadow dark:text-amber-light' : ''" data-test="rail-waiting-count">{{ open }}</span>
    </button>
    <NewSessionDialog v-if="newOpen" @close="newOpen = false" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import EarlyRows from "@/features/shell/rail/EarlyRows.vue"
import { NewSessionDialog } from "@/features/shell/newSession/lazyDialog"
import { useGoToApp } from "@/features/shell/rail/useOpenStudio"
import { isPatient, openCount } from "@/features/shell/waiting/model"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The Terrarium sidebar's way in: start a session, then the lab (back in Terrarium mode),
 * history, pearls and library, and while something is open for the user, that.
 */
const tabs = useTabsStore()
const { t } = useI18n()
const goTo = useGoToApp()
const newOpen = ref(false)
const waiting = useWaiting()
const WAITING = { id: "waiting", tab: { kind: "waiting", id: "waiting" } }
const open = computed(() => openCount(waiting.elsewhere.value))
const held = computed(() => waiting.elsewhere.value.some((item) => !isPatient(item)))

function go(item) {
  if (item.id === "lab") goTo("terrarium")
  else tabs.openTab(item.tab)
}

const items = computed(() => [
  { id: "lab", label: t("lab.rail.lab"), icon: "i-carbon-home", tab: { kind: "dashboard", id: "dashboard" } },
  { id: "history", label: t("lab.history.title"), icon: "i-carbon-recently-viewed", tab: { kind: "saved-sessions", id: "saved-sessions" } },
  { id: "pearls", label: t("pearl.list.title"), icon: "i-carbon-paint-brush", tab: { kind: "pearls", id: "pearls" } },
  { id: "library", label: t("lab.library.title"), icon: "i-carbon-catalog", tab: { kind: "catalog", id: "catalog" } },
])

function isActive(item) {
  return tabs.activeId === item.tab.id
}
</script>
