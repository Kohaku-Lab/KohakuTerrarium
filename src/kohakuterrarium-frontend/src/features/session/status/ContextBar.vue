<template>
  <div class="flex flex-col gap-1" :data-test="`context-bar-${row.name}`">
    <div class="flex flex-wrap items-center gap-x-1.5 kt-text-body">
      <span class="min-w-0 flex-auto flex items-center gap-1.5">
        <span class="truncate" :title="row.name" :class="active ? 'font-semibold text-iolite dark:text-iolite-light' : 'text-warm-700 dark:text-warm-200'">{{ row.name }}</span>
        <span v-if="row.privileged" class="i-carbon-security kt-text-body text-iolite/80 shrink-0" />
      </span>
      <span v-if="row.maxContext" class="font-mono kt-text-caption shrink-0" :class="TONE[row.tone]">{{ formatTokens(row.lastPrompt) }} / {{ formatTokens(row.limit) }} · {{ row.pct }}%</span>
      <span v-else class="font-mono kt-text-caption text-warm-400 shrink-0">{{ formatTokens(row.lastPrompt) }}</span>
    </div>
    <div class="relative h-1.5 rounded-full bg-warm-100 dark:bg-warm-800 overflow-hidden">
      <div class="absolute inset-y-0 left-0 rounded-full" :class="BAR[row.tone]" :style="{ width: `${row.pct}%` }" />
      <div v-if="row.compactPct && !kept" class="absolute inset-y-0 w-px bg-amber" :style="{ left: `${row.compactPct}%` }" :title="t('status.compactAt', { pct: row.compactPct })" />
    </div>
    <span v-if="kept" class="kt-text-caption text-warm-500 dark:text-warm-400" data-test="context-kept">{{ t("status.contextKept", { limit: formatTokens(row.limit), max: formatTokens(row.maxContext) }) }}</span>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { formatTokens } from "@/platform/cost/usage"
import { useV2T } from "@/platform/i18n/sessionTexts"

/** One creature's context fill, with the compaction mark or, when it is kept shorter than its model holds, both sizes. */
const props = defineProps({
  row: { type: Object, required: true },
  active: { type: Boolean, default: false },
})

const TONE = { ok: "text-warm-500", warn: "text-amber", bad: "text-coral" }
const BAR = { ok: "bg-aquamarine", warn: "bg-amber", bad: "bg-coral" }

const t = useV2T()
const kept = computed(() => props.row.limit < props.row.maxContext && props.row.compactPct >= 100)
</script>
