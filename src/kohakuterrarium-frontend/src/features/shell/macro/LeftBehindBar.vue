<template>
  <div v-if="leftBehind.length" ref="bar" class="kt-left-bar kt-tap fixed top-0 inset-x-0 z-40 flex items-center gap-2 pl-3 pr-1.5 py-1 kt-text-body border-b border-amber/40 text-warm-800 dark:text-warm-100" role="status" data-test="left-behind">
    <span class="i-carbon-warning shrink-0 text-amber" aria-hidden="true" />
    <span class="flex-1 min-w-0 max-h-[30vh] overflow-y-auto [overflow-wrap:anywhere]">{{ t("shell.leave.behind", { what: listText(leftBehind.map(named)) }) }}</span>
    <button type="button" class="shrink-0 inline-flex items-center justify-center w-6 h-6 rounded-md hover:bg-amber/15" :title="t('common.close')" :aria-label="t('common.close')" data-test="left-behind-close" @click="leftBehind = []"><span class="i-carbon-close" /></button>
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useTopBar } from "@/design/dom/useTopBar"
import { useI18n } from "@/platform/i18n/i18n"
import { listText } from "@/platform/i18n/listText"
import { leftBehind } from "@/state/tabs/leftBehind"

/** The kinds that are told in the same words. */
const SWITCHED_OFF = ["tool", "subagent", "plugin", "skill"]

/** Above the page, which starts below it: what a creature or a team was kept without. */
const { t } = useI18n()
const bar = ref(null)
useTopBar(bar)

function named({ creature, kind, name }) {
  const what = t(`shell.leave.behind.${SWITCHED_OFF.includes(kind) ? "off" : kind}`, { name })
  return creature ? t("shell.leave.behind.of", { creature, what }) : what
}
</script>

<style scoped>
.kt-left-bar {
  background: color-mix(in srgb, var(--kg-mark-amber) 14%, var(--kg-card));
  padding-top: calc(0.25rem + env(safe-area-inset-top));
}
</style>
