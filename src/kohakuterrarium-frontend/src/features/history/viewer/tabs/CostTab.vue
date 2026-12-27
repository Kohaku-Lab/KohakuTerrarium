<template>
  <div class="h-full min-h-0 overflow-y-auto p-4 tight:px-0 flex flex-col gap-4">
    <!-- Header row: aggregate toggle (default ON) + agent picker (when single-mode) -->
    <div class="flex flex-wrap items-center gap-3 kt-text-caption">
      <el-checkbox v-model="aggregateMode">{{ t("sessionViewer.cost.aggregate") }}</el-checkbox>
      <div v-if="!aggregateMode && agents.length > 1" class="flex items-center gap-2">
        <span class="text-warm-400">{{ t("sessionViewer.trace.filters.agent") }}:</span>
        <el-select :aria-label="t('sessionViewer.trace.filters.agent')" v-model="agent" size="small" style="width: 160px">
          <el-option v-for="a in agents" :key="a" :value="a" :label="detail.labelOf(a)" />
        </el-select>
      </div>
      <span class="ml-auto text-warm-400 kt-text-caption">{{ aggregateMode ? t("sessionViewer.cost.aggregateHint") : "" }}</span>
    </div>

    <!-- Loading / empty -->
    <div v-if="rollup.loading && !turns.length" class="card p-4 text-secondary kt-text-body">{{ t("common.loading") }}</div>
    <div v-else-if="!turns.length && rollup.error" class="card p-4 text-coral-shadow dark:text-coral-light kt-text-body" role="alert">
      {{ rollup.error }}
      <button class="ml-2 text-iolite hover:underline" @click="rollup.refresh().catch(() => {})">{{ t("common.retry") }}</button>
    </div>
    <div v-else-if="!turns.length" class="card p-4 text-secondary kt-text-body">{{ t("sessionViewer.trace.empty") }}</div>

    <template v-else>
      <!-- Totals (now includes cached) -->
      <div class="card p-4 grid grid-cols-5 tight:grid-cols-2 gap-3 kt-text-body">
        <Stat :label="t('sessionViewer.overview.turns')" :value="String(turns.length)" />
        <Stat :label="t('common.in')" :value="formatTokens(totalIn)" />
        <Stat :label="t('common.completion')" :value="formatTokens(totalOut)" />
        <Stat :label="t('common.cached')" :value="formatTokens(totalCached)" />
        <div class="flex flex-col gap-0.5" data-test="cost-total">
          <span class="kt-text-micro text-warm-400">{{ t("sessionViewer.cost.total") }}</span>
          <CostAmount class="font-medium" :cost="totalCost" :digits="2" />
        </div>
      </div>

      <!-- Per-turn bar chart -->
      <div class="card p-3 flex flex-col gap-2">
        <div class="flex items-center kt-text-caption text-warm-400">
          <span>{{ costAvailable ? t("sessionViewer.cost.unit.cost") : t("sessionViewer.cost.unit.tokens") }}</span>
          <span class="ml-auto font-mono">{{ t("sessionViewer.cost.range", { n: lastTurnIndex }) }}</span>
        </div>
        <div class="flex items-end gap-px h-32 min-w-0">
          <button v-for="t2 in turns" :key="t2.turn_index" class="flex-1 min-w-[3px] max-w-10 rounded-t transition-colors" :class="barClass(t2)" :style="{ height: heightFor(t2) }" :title="tooltipFor(t2)" @click="toggleTurn(t2.turn_index)" />
        </div>
      </div>

      <!-- All-turns list with expandable per-agent breakdown -->
      <div class="card p-3 flex flex-col gap-1">
        <div class="kt-text-micro text-warm-400 mb-1">{{ t("sessionViewer.cost.perTurn") }}</div>
        <div class="cost-row grid items-center gap-2 kt-text-micro text-warm-400 px-1 pb-1 border-b border-warm-200 dark:border-warm-700">
          <span>#</span>
          <span class="cost-marks"></span>
          <span class="text-right">{{ t("common.in") }}</span>
          <span class="text-right">{{ t("common.completion") }}</span>
          <span class="text-right">{{ t("common.cached") }}</span>
          <span class="text-right">{{ t("sessionViewer.overview.cost") }}</span>
          <span></span>
        </div>
        <template v-for="t2 in turns" :key="t2.turn_index">
          <button class="cost-row grid items-center gap-2 kt-text-body text-left px-1 py-1.5 rounded hover:bg-warm-50 dark:hover:bg-warm-800/50" :aria-expanded="expandedTurns.has(t2.turn_index)" data-test="cost-turn" @click="toggleTurn(t2.turn_index)">
            <span class="font-mono text-warm-500">#{{ t2.turn_index }}</span>
            <span class="cost-marks flex flex-wrap items-center gap-x-2 min-w-0">
              <span v-if="t2.has_error" class="px-1 py-0 rounded bg-coral/15 text-coral-shadow dark:text-coral-light kt-text-micro font-mono">{{ t("sessionViewer.mark.error") }}</span>
              <span v-if="t2.compacted" class="px-1 py-0 rounded bg-amber/15 text-amber-shadow dark:text-amber-light kt-text-micro font-mono">{{ t("sessionViewer.mark.compact") }}</span>
              <span v-if="(t2.breakdown || []).length > 1" class="text-warm-400 kt-text-micro">{{ t("sessionViewer.cost.nAgents", { n: t2.breakdown.length }) }}</span>
            </span>
            <span class="text-right font-mono text-warm-700 dark:text-warm-300">{{ formatTokens(t2.tokens_in) }}</span>
            <span class="text-right font-mono text-warm-700 dark:text-warm-300">{{ formatTokens(t2.tokens_out) }}</span>
            <span class="text-right font-mono" :class="t2.tokens_cached ? 'text-aquamarine-shadow dark:text-aquamarine-light' : 'text-warm-400'">{{ formatTokens(t2.tokens_cached) }}</span>
            <span class="text-right font-mono text-warm-700 dark:text-warm-300"><CostShort :record="t2" /></span>
            <span class="i-carbon-chevron-right transition-transform shrink-0 justify-self-end" :class="expandedTurns.has(t2.turn_index) ? 'rotate-90 text-iolite' : 'text-warm-400'" />
          </button>
          <!-- Per-agent breakdown when expanded -->
          <div v-if="expandedTurns.has(t2.turn_index) && (t2.breakdown || []).length" class="ml-4 max-sm:ml-0 mb-2 pl-3 max-sm:px-1 border-l max-sm:border-l-0 border-warm-200 dark:border-warm-700 flex flex-col gap-0.5">
            <div v-for="(b, i) in t2.breakdown" :key="`${t2.turn_index}-${b.agent}-${i}`" class="cost-row grid items-center gap-2 kt-text-caption py-0.5">
              <span class="cost-who flex items-baseline gap-2 min-w-0">
                <span class="shrink-0 font-mono kt-text-micro" :class="b.kind === 'attached' ? 'text-aquamarine-shadow dark:text-aquamarine-light' : 'text-warm-400'">{{ kindText(b.kind) }}</span>
                <span class="font-mono text-warm-500 truncate">{{ detail.labelOf(b.agent) }}</span>
              </span>
              <span class="text-right font-mono text-warm-600 dark:text-warm-400">{{ formatTokens(b.tokens_in) }}</span>
              <span class="text-right font-mono text-warm-600 dark:text-warm-400">{{ formatTokens(b.tokens_out) }}</span>
              <span class="text-right font-mono" :class="b.tokens_cached ? 'text-aquamarine-shadow dark:text-aquamarine-light' : 'text-warm-400'">{{ formatTokens(b.tokens_cached) }}</span>
              <span class="text-right font-mono text-warm-600 dark:text-warm-400"><CostShort :record="b" /></span>
              <span></span>
            </div>
          </div>
        </template>
      </div>

      <!-- Top spenders for quick navigation -->
      <div v-if="topSpenders.length" class="card p-3 flex flex-col gap-2">
        <div class="kt-text-micro text-warm-400">{{ t("sessionViewer.cost.topSpenders") }}</div>
        <div class="flex flex-col gap-1">
          <button v-for="ht in topSpenders" :key="ht.turn_index" class="text-left flex items-center gap-2 kt-text-body -mx-2 px-2 py-1.5 rounded hover:bg-warm-200/60 dark:hover:bg-warm-800" @click="openTurn(ht.turn_index)">
            <span class="font-mono text-warm-500 w-12 shrink-0">#{{ ht.turn_index }}</span>
            <span class="flex-1 min-w-0 text-warm-700 dark:text-warm-300">{{ ht.cost_usd != null ? `$${Number(ht.cost_usd).toFixed(3)}` : t("sessionViewer.tokens.count", { n: formatTokens((Number(ht.tokens_in) || 0) + (Number(ht.tokens_out) || 0)) }) }}</span>
            <span class="font-mono text-warm-400 shrink-0 kt-text-caption">{{ tokensOf(ht) }}</span>
          </button>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, h, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"

import { useFollowed } from "@/state/sessions/saved/followed"
import { useKept } from "@/state/sessions/saved/kept"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { formatTokens } from "@/platform/cost/usage"
import { useTurnRollupStore } from "@/features/history/viewer/turnRollup"
import { costIn, hasCost, sumCosts } from "@/platform/cost/cost"
import CostAmount from "@/platform/cost/CostAmount.vue"
import CostShort from "@/platform/cost/CostShort.vue"
import { useTokenWords } from "@/platform/cost/tokenWords"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const tokenWords = useTokenWords()
const tokensOf = (turn) => tokenWords({ in: turn.tokens_in, cached: turn.tokens_cached, out: turn.tokens_out })
const detail = useSessionDetailStore()
const rollup = useTurnRollupStore()
const router = useRouter()
const route = useRoute()

const aggregateMode = ref(true)
const agent = ref("")
const expandedTurns = ref(new Set())
useKept(detail, "cost", { aggregateMode, agent, expandedTurns })
useFollowed(detail, () => rollup.refresh())
watch(
  () => rollup.error,
  (error) => error && detail.live && detail.missed(),
)

const agents = computed(() => detail.agents || [])
const turns = computed(() => rollup.turns)
const lastTurnIndex = computed(() => (turns.value.length ? turns.value[turns.value.length - 1].turn_index : 0))

// In aggregate mode the HEADER totals come from the same graph-wide
// ``summary.totals`` the Overview tab uses — the per-turn rollup rows
// drop turn_index<=0 (channel-driven, turn-less usage), so summing them
// under-reports a multi-creature graph. The per-turn rows below stay
// rollup-driven for the breakdown table (UXI-03).
const summaryTotals = computed(() => detail.summary?.totals || null)
const useSummary = computed(() => aggregateMode.value && !!summaryTotals.value)

const totalIn = computed(() => (useSummary.value ? Number(summaryTotals.value.tokens?.prompt) || 0 : turns.value.reduce((s, r) => s + (Number(r.tokens_in) || 0), 0)))
const totalOut = computed(() => (useSummary.value ? Number(summaryTotals.value.tokens?.completion) || 0 : turns.value.reduce((s, r) => s + (Number(r.tokens_out) || 0), 0)))
const totalCached = computed(() => (useSummary.value ? Number(summaryTotals.value.tokens?.cached) || 0 : turns.value.reduce((s, r) => s + (Number(r.tokens_cached) || 0), 0)))
const costOf = (r) => costIn(r, (Number(r.tokens_in) || 0) + (Number(r.tokens_out) || 0))
const totalCost = computed(() => (useSummary.value && hasCost(summaryTotals.value) ? costIn(summaryTotals.value) : sumCosts(turns.value.map(costOf))))
// Left rollup-based: it drives the per-turn bar chart's cost-vs-tokens
// mode, which must match the per-turn rows (not the summary header).
const costAvailable = computed(() => turns.value.some((r) => Number(r.cost_usd) > 0))

const maxCost = computed(() => Math.max(...turns.value.map((r) => Number(r.cost_usd) || 0), 1e-9))
const maxTok = computed(() => Math.max(...turns.value.map((r) => (Number(r.tokens_in) || 0) + (Number(r.tokens_out) || 0)), 1))

const topSpenders = computed(() => {
  const ranked = [...turns.value].sort((a, b) => {
    if (costAvailable.value) return (Number(b.cost_usd) || 0) - (Number(a.cost_usd) || 0)
    const av = (Number(a.tokens_in) || 0) + (Number(a.tokens_out) || 0)
    const bv = (Number(b.tokens_in) || 0) + (Number(b.tokens_out) || 0)
    return bv - av
  })
  return ranked.slice(0, 5)
})

function heightFor(turn) {
  const v = costAvailable.value ? (Number(turn.cost_usd) || 0) / maxCost.value : ((Number(turn.tokens_in) || 0) + (Number(turn.tokens_out) || 0)) / maxTok.value
  return `${Math.max(2, Math.min(100, v * 100))}%`
}

function barClass(turn) {
  if (turn.has_error) return "bg-coral hover:bg-coral/90"
  return "bg-iolite-mark opacity-70 hover:opacity-100"
}

const KINDS = { main: "sessionViewer.trace.filters.agent", attached: "sessionViewer.overview.attached", subagent: "sessionViewer.type.subagent" }
const kindText = (kind) => (KINDS[kind] ? t(KINDS[kind]) : kind)

function tooltipFor(turn) {
  const parts = [`#${turn.turn_index}`]
  if (turn.cost_usd != null) parts.push(`$${Number(turn.cost_usd).toFixed(3)}`)
  parts.push(tokensOf(turn))
  if (turn.breakdown?.length) parts.push(t("sessionViewer.cost.nAgents", { n: turn.breakdown.length }))
  return parts.join("  ·  ")
}

function toggleTurn(ti) {
  const next = new Set(expandedTurns.value)
  if (next.has(ti)) next.delete(ti)
  else next.add(ti)
  expandedTurns.value = next
}

function openTurn(turnIndex) {
  detail.setTab("trace")
  router.replace({ query: { ...route.query, tab: "trace", turn: turnIndex } })
}

watch(
  () => JSON.stringify([detail.name, aggregateMode.value ? null : agent.value || agents.value[0] || null, aggregateMode.value]),
  (key, before) => {
    const [name, target, agg] = JSON.parse(key)
    if (!name) return
    if (!agg && !agent.value && target) agent.value = target
    if (before) expandedTurns.value = new Set()
    rollup.load(name, target, { aggregate: agg })
  },
  { immediate: true },
)

const Stat = (props) => {
  return h("div", { class: "flex flex-col gap-0.5" }, [h("span", { class: "kt-text-micro text-warm-400" }, props.label), h("span", { class: "font-medium text-warm-700 dark:text-warm-300" }, String(props.value ?? "—"))])
}
Stat.props = ["label", "value"]
</script>

<style scoped>
.cost-row {
  grid-template-columns: 3rem 1fr repeat(4, 5rem) 2rem;
}
.cost-who {
  grid-column: 1 / 3;
}
@media (max-width: 639px) {
  .cost-row {
    grid-template-columns: 2rem repeat(4, minmax(0, 1fr)) 1rem;
    gap: 0 0.25rem;
  }
  .cost-marks {
    grid-area: 2 / 2 / auto / -1;
  }
  /* The name has the first line, the numbers stay under their headings. */
  .cost-who {
    grid-column: 1 / -1;
  }
  .cost-who + span {
    grid-column: 2;
  }
}
</style>
