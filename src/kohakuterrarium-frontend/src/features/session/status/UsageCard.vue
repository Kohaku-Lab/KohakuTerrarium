<template>
  <div class="kt-v2-card p-4 flex flex-col gap-2 min-h-0" data-test="status-usage-card">
    <div class="flex items-center gap-2">
      <span class="i-carbon-meter text-amber" />
      <h3 class="kt-text-body font-semibold text-warm-700 dark:text-warm-200">{{ t("status.usage") }}</h3>
      <span class="min-w-0 truncate kt-text-caption text-warm-400">{{ t("status.sessionScope") }}</span>
    </div>
    <div class="grid grid-cols-[repeat(auto-fit,minmax(8.5rem,1fr))] gap-x-3 gap-y-1.5 kt-text-caption">
      <div class="flex justify-between gap-2">
        <span class="text-warm-400">{{ t("status.promptIn") }}</span
        ><span class="font-mono text-warm-700 dark:text-warm-300">{{ tokens(totals.prompt) }}</span>
      </div>
      <div class="flex justify-between gap-2">
        <span class="text-warm-400">{{ t("status.completion") }}</span
        ><span class="font-mono text-warm-700 dark:text-warm-300">{{ tokens(totals.completion) }}</span>
      </div>
      <div class="flex justify-between gap-2">
        <span class="text-warm-400">{{ t("status.cached") }}</span
        ><span class="font-mono text-aquamarine">{{ tokens(totals.cached) }}</span>
      </div>
      <div class="flex justify-between gap-2">
        <span class="text-warm-400">{{ t("status.total") }}</span
        ><span class="font-mono text-warm-700 dark:text-warm-300">{{ tokens(totalTokens) }}</span>
      </div>
      <div v-if="totalTokens" class="col-span-full flex justify-between gap-3" data-test="usage-cost">
        <span class="text-warm-400">{{ t("set.cost.estimate") }}</span>
        <CostAmount class="text-right kt-text-body" :cost="totals.cost" />
      </div>
    </div>
    <div v-if="contexts.length" class="kt-v2-line mt-1 pt-2 border-t flex flex-col gap-2">
      <span class="kt-text-caption text-warm-400">{{ t("status.contextPerAgent") }}</span>
      <div class="flex flex-col gap-2 max-h-37 max-md:max-h-none overflow-y-auto max-md:overflow-visible pr-1">
        <ContextBar v-for="row in contexts" :key="row.name" :row="row" :active="row.name === activeContext?.name" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { rosterPending } from "@/features/session/model/sessionModel"
import { formatTokens } from "@/features/session/model/status/statusModel"
import { useContextFill, useUsage } from "@/features/session/model/status/useUsage"
import { useV2T } from "@/features/session/model/v2Strings"
import ContextBar from "@/features/session/status/ContextBar.vue"
import CostAmount from "@/platform/cost/CostAmount.vue"

/** Session-wide token totals and what they cost, then each agent's own context fill. */
const ctx = useSessionV2()
const t = useV2T()
const { totals, totalTokens } = useUsage(ctx)
const { contexts, activeContext } = useContextFill(ctx)
const tokens = (n) => (rosterPending(ctx.instance.value) ? "–" : formatTokens(n))
</script>
