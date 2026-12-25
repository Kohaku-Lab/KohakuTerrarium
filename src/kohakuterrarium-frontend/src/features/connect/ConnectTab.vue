<template>
  <SymbiontPage v-if="id" :id="id" :key="id" @gone="tabs.closeTab(tab.id)" />
  <div v-else class="kt-tap kt-v2 kt-v2-canvas h-full overflow-y-auto overscroll-contain" data-test="connect-page">
    <div class="max-w-xl mx-auto px-4 sm:px-6 py-6 flex flex-col gap-4">
      <h1 class="m-0 kt-text-title font-semibold text-warm-800 dark:text-warm-100">{{ t("programs.title") }}</h1>
      <ConnectPanel :key="tab.startRequest || 0" :start="tab.start || ''" :program="tab.program || ''" />
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import ConnectPanel from "@/features/connect/ConnectPanel.vue"
import SymbiontPage from "@/features/symbionts/page/SymbiontPage.vue"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/** The tab of an outside agent that manages KT; without one, the way to connect Claude Code, Codex, agy and others. */
const props = defineProps({ tab: { type: Object, required: true } })

const id = computed(() => (props.tab.id.startsWith("symbiont:") ? props.tab.id.slice("symbiont:".length) : ""))
const tabs = useTabsStore()
const { t } = useI18n()
</script>
