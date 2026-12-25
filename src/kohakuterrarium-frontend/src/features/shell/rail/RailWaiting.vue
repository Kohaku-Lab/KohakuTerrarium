<template>
  <button v-if="open || active" type="button" class="flex items-center gap-2 px-3 py-1.5 kt-text-body text-left transition-colors" :aria-current="active ? 'page' : undefined" :class="active ? 'text-warm-800 dark:text-warm-200 bg-warm-300/50 dark:bg-warm-700/50 font-medium' : 'text-warm-600 dark:text-warm-400 hover:bg-warm-300/50 dark:hover:bg-warm-700/50 hover:text-warm-800 dark:hover:text-warm-200'" data-test="rail-nav-waiting" @click="go">
    <span class="kt-text-body shrink-0 i-carbon-help" :class="held ? 'text-amber' : ''" />
    <span class="flex-1 min-w-0 truncate">{{ t("question.list") }}</span>
    <span v-if="open" class="kt-text-caption font-medium tabular-nums" :class="held ? 'text-amber-shadow dark:text-amber-light' : ''" data-test="rail-waiting-count">{{ open }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { useAppMode } from "@/features/shell/rail/useAppMode"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/** What is open for the user, as a row of the sidebar while there is something. Beside Studio, whose place the list would take, it leads to the only one at once. */
const { t } = useI18n()
const tabs = useTabsStore()
const { inStudio } = useAppMode()
const { count: open, held, lead } = useWaiting()
const active = computed(() => !inStudio.value && tabs.activeId === "waiting")

const go = () => void (inStudio.value ? lead() : tabs.openTab({ kind: "waiting", id: "waiting" }))
</script>
