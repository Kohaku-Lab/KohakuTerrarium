<template>
  <details v-if="left.length" class="kt-v2-line border-t" data-test="status-left">
    <summary class="px-4 py-2 min-h-9 tight:min-h-11 flex items-center gap-2 cursor-pointer list-none kt-text-caption text-warm-500 hover:text-warm-700 dark:hover:text-warm-200">
      <span class="kt-v2-left-mark i-carbon-chevron-right shrink-0 transition-transform" />
      <span class="flex-1 min-w-0 truncate">{{ t("status.left", { n: left.length }) }}</span>
      <span class="shrink-0 font-mono">{{ formatTokens(together) }}</span>
    </summary>
    <button v-for="one in left" :key="one.name" type="button" class="w-full min-h-8 tight:min-h-12 pl-9.5 pr-4 py-1 flex items-center gap-3 text-left kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-50 dark:hover:bg-warm-800/40" :title="t('status.left.read')" :aria-label="`${t('status.left.read')}: ${one.shown}`" :data-test="`status-left-${one.name}`" @click="read(one)">
      <span class="flex-1 min-w-0 flex items-center gap-3 tight:flex-col tight:items-start tight:gap-0">
        <span class="flex-1 min-w-0 max-w-full flex items-center gap-2"
          ><span class="truncate">{{ one.shown }}</span
          ><SiteChip v-if="one.node" :node-id="one.node"
        /></span>
        <CostAmount v-if="one.total" class="text-right tight:text-left kt-text-caption" :cost="one.cost" />
      </span>
      <span class="w-16 shrink-0 text-right font-mono kt-text-caption">{{ formatTokens(one.total) }}</span>
      <span class="i-carbon-chevron-right shrink-0 text-warm-400" />
    </button>
  </details>
</template>

<script setup>
import { computed } from "vue"

import { formatTokens } from "@/platform/cost/usage"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { openSavedCreature } from "@/features/history/list/openSavedCreature"
import { savedSessionName } from "@/features/session/model/savedSession"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useUsage } from "@/features/session/model/status/useUsage"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import CostAmount from "@/platform/cost/CostAmount.vue"

/** The creatures that are not in the session any more: what each used, and its conversation to read. */
const ctx = useSessionV2()
const t = useV2T()
const { left } = useUsage(ctx)
const together = computed(() => left.value.reduce((n, one) => n + one.total, 0))
const { name: title } = useSessionTitle({ target: () => ctx.instanceId.value, given: () => [ctx.instance.value?.config_name] })
const read = (one) => openSavedCreature(savedSessionName(ctx), title.value, one.name)
</script>

<style scoped>
details[open] .kt-v2-left-mark {
  transform: rotate(90deg);
}
</style>
