<template>
  <div class="kt-v2-usage h-full min-h-0 overflow-y-auto" data-test="v2-widget-usage">
    <div v-if="contexts.length" class="kt-v2-line px-3 py-3 border-b flex flex-col gap-2">
      <span class="kt-text-micro uppercase tracking-wide text-warm-400">{{ t("status.contextPerAgent") }}</span>
      <ContextBar v-for="row in contexts" :key="row.name" :row="row" :active="row.key === activeContext?.key" />
    </div>

    <div class="px-3 pt-2.5 kt-text-micro uppercase tracking-wide text-warm-400">{{ t("status.sessionScope") }}</div>
    <div class="kt-v2-usage-cells kt-v2-line grid grid-cols-4 border-b text-center">
      <div v-for="cell in cells" :key="cell.key" class="py-2.5 flex flex-col gap-0.5">
        <span class="font-mono kt-text-body" :class="cell.tone">{{ formatTokens(cell.value) }}</span>
        <span class="kt-text-micro text-warm-400">{{ t(cell.key) }}</span>
      </div>
    </div>
    <div v-if="anyUsed" class="kt-v2-line px-3 py-2.5 border-b flex justify-between gap-3 kt-text-caption" data-test="usage-cost">
      <span class="text-warm-500">{{ t("set.cost.estimate") }}</span>
      <CostAmount class="text-right kt-text-body" :cost="totals.cost" />
    </div>

    <div v-if="!anyUsed" class="px-3 py-6 text-center kt-text-caption text-warm-400">{{ t("set.cost.empty") }}</div>
    <div v-for="r in shares" :key="r.key" class="px-3 py-2 flex flex-col gap-1 hover:bg-warm-200/60 dark:hover:bg-warm-800/60">
      <div class="flex items-center gap-2 kt-text-body">
        <span class="truncate flex-1 text-warm-800 dark:text-warm-100 font-medium">{{ r.label }}</span>
        <span class="font-mono kt-text-caption text-warm-500">{{ formatTokens(r.total) }}</span>
        <span class="font-mono kt-text-micro text-warm-400 w-9 text-right">{{ r.pct }}%</span>
      </div>
      <div class="h-1 rounded-full bg-warm-100 dark:bg-warm-800 overflow-hidden">
        <div class="h-full rounded-full" :class="r.sub ? 'bg-taaffeite/60' : 'bg-iolite-mark opacity-75'" :style="{ width: `${r.pct}%` }" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { tabLabel } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { formatTokens, percentOf } from "@/platform/cost/usage"
import { useContextFill, useUsage } from "@/features/session/model/status/useUsage"
import { useV2T } from "@/platform/i18n/sessionTexts"
import ContextBar from "@/features/session/status/ContextBar.vue"
import CostAmount from "@/platform/cost/CostAmount.vue"

/** Token use: each agent's own context fill, then the whole session's totals, what they cost, and the share of each conversation, of the sub-agents and of the side conversations. */
defineProps({ mode: { type: String, default: "widget" } })

const ctx = useSessionV2()
const t = useV2T()
const { totals, totalTokens, rows, left, helpers, anyUsed } = useUsage(ctx)
const { contexts, activeContext } = useContextFill(ctx)

const shares = computed(() => {
  const out = rows.value.map((r) => ({
    key: r.source,
    label: tabLabel(r.source, ctx.chat._rootSourceName),
    total: r.total,
    sub: false,
  }))
  for (const one of left.value.filter((r) => r.total)) out.push({ key: `left:${one.name}`, label: t("widget.usage.left", { name: one.name }), total: one.total, sub: false })
  for (const one of helpers.value.filter((r) => r.total)) out.push({ key: `helpers:${one.key}`, label: t(`widget.usage.${one.key}`), total: one.total, sub: true })
  return out.map((r) => ({ ...r, pct: percentOf(r.total, totalTokens.value) }))
})

const cells = computed(() => [
  { key: "status.promptIn", value: totals.value.prompt, tone: "text-warm-700 dark:text-warm-200" },
  { key: "status.completion", value: totals.value.completion, tone: "text-warm-700 dark:text-warm-200" },
  { key: "status.cached", value: totals.value.cached, tone: "text-aquamarine" },
  { key: "status.total", value: totalTokens.value, tone: "text-iolite dark:text-iolite-light" },
])
</script>

<style scoped>
.kt-v2-usage {
  container-type: inline-size;
}
/* A narrow window shows the four totals in two rows. */
@container (max-width: 19.5rem) {
  .kt-v2-usage-cells {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .kt-v2-usage-cells > :nth-child(n + 3) {
    padding-top: 0;
  }
}
</style>
