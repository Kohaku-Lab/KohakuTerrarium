<template>
  <div ref="page" class="h-full min-h-0 overflow-y-auto" @scroll.passive="top = page.scrollTop">
    <div v-if="!detail.summary && (detail.loadingSummary || (detail.live && detail.summaryStatus !== 'success'))" class="card p-6 text-secondary kt-text-body">{{ t("common.loading") }}</div>
    <div v-else-if="!detail.summary && detail.summaryError" class="card p-6 text-coral-shadow dark:text-coral-light kt-text-body" role="alert">
      {{ detail.summaryError }}
      <button class="ml-2 text-iolite hover:underline" @click="detail.requestReload()">{{ t("common.retry") }}</button>
    </div>
    <div v-else-if="!detail.summary" class="card p-6 text-secondary kt-text-body">{{ t("sessionViewer.overview.empty") }}</div>

    <div v-else class="flex flex-col gap-3">
      <SessionIdentityCard v-if="detail.name" :session-name="detail.name" />
      <!-- Header card: timestamps + lineage + status -->
      <div class="card p-4 flex flex-col gap-2">
        <div class="grid grid-cols-2 tight:grid-cols-1 gap-3 kt-text-caption">
          <Field :label="t('sessionViewer.overview.started')" :value="formatDate(summary.created_at)" />
          <Field :label="t('sessionViewer.overview.lastActive')" :value="formatDate(summary.last_active)" />
          <Field :label="t('sessionViewer.overview.status')">
            <span :class="statusClass" data-test="overview-status">{{ statusText }}</span>
          </Field>
          <Field :label="t('sessionViewer.overview.format')" :value="`v${summary.format_version || 1}`" />
        </div>
        <div v-if="lineageDescription" class="kt-text-caption text-warm-600 dark:text-warm-400">
          <span class="text-warm-400 mr-1">{{ t("sessionViewer.overview.lineage") }}:</span> {{ lineageDescription }}
        </div>
        <MergedSessions class="!hidden lt-lg:!flex narrow:!flex" />
      </div>

      <!-- Counts -->
      <div class="card p-4 flex flex-col gap-2">
        <div class="kt-text-micro text-warm-400">{{ t("sessionViewer.overview.counts") }}</div>
        <div class="grid grid-cols-[repeat(auto-fill,minmax(max(9.5rem,25%-0.75rem),1fr))] gap-3 kt-text-body">
          <Stat :label="t('sessionViewer.overview.turns')" :value="totals.turns" />
          <Stat :label="t('sessionViewer.overview.toolCalls')" :value="totals.tool_calls" />
          <Stat :label="t('sessionViewer.overview.errors')" :value="totals.errors" tone="error" />
          <Stat :label="t('sessionViewer.overview.compacts')" :value="totals.compacts" />
          <Stat :label="t('sessionViewer.overview.forks')" :value="totals.forks" />
          <Stat :label="t('sessionViewer.overview.attached')" :value="totals.attached_agents" />
        </div>
      </div>

      <!-- Tokens + cost -->
      <div class="card p-4 flex flex-col gap-2">
        <div class="kt-text-micro text-warm-400">{{ t("sessionViewer.overview.tokens") }} / {{ t("sessionViewer.overview.cost") }}</div>
        <div class="grid grid-cols-[repeat(auto-fill,minmax(max(9.5rem,25%-0.75rem),1fr))] gap-3 kt-text-body">
          <Stat :label="t('common.in')" :value="formatTokens(totals.tokens && totals.tokens.prompt)" />
          <Stat :label="t('common.completion')" :value="formatTokens(totals.tokens && totals.tokens.completion)" />
          <Stat :label="t('common.cached')" :value="formatTokens(totals.tokens && totals.tokens.cached)" />
          <div class="flex flex-col gap-0.5" data-test="overview-cost">
            <span class="kt-text-micro text-warm-400">{{ t("sessionViewer.overview.cost") }}</span>
            <CostAmount v-if="cost" class="font-medium" :cost="cost" :digits="2" />
            <span v-else class="font-medium text-warm-700 dark:text-warm-300">{{ t("sessionViewer.overview.noCost") }}</span>
          </div>
        </div>
      </div>

      <!-- Hot turns -->
      <div v-if="summary.hot_turns && summary.hot_turns.length" class="card p-4 flex flex-col gap-2">
        <div class="kt-text-micro text-warm-400">{{ t("sessionViewer.overview.hotTurns") }}</div>
        <div class="grid grid-cols-1 gap-1.5">
          <button v-for="ht in summary.hot_turns" :key="`${ht.agent}:${ht.turn_index}`" class="text-left flex items-center gap-2 kt-text-body -mx-2 px-2 py-1.5 rounded hover:bg-warm-200/60 dark:hover:bg-warm-800" @click="openTurn(ht)">
            <span class="font-mono text-warm-500 w-12 shrink-0">#{{ ht.turn_index }}</span>
            <span class="font-mono text-warm-400 w-20 shrink-0 truncate">{{ detail.labelOf(ht.agent) }}</span>
            <span class="text-warm-700 dark:text-warm-300">{{ ht.cost_usd != null ? `$${Number(ht.cost_usd).toFixed(3)}` : t("sessionViewer.tokens.count", { n: formatTokens((Number(ht.tokens_in) || 0) + (Number(ht.tokens_out) || 0)) }) }}</span>
          </button>
        </div>
      </div>

      <!-- Actions row -->
      <div class="card p-3 flex flex-wrap items-center gap-2 kt-text-caption">
        <el-dropdown trigger="click" @command="onExport">
          <el-button size="small" plain>
            <span class="i-carbon-export mr-1" />{{ t("sessionViewer.export.menu") }}
            <span class="i-carbon-chevron-down ml-1 kt-text-micro" />
          </el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="file">{{ t("sessionViewer.export.file") }}</el-dropdown-item>
              <el-dropdown-item command="md">{{ t("sessionViewer.export.markdown") }}</el-dropdown-item>
              <el-dropdown-item command="html">{{ t("sessionViewer.export.html") }}</el-dropdown-item>
              <el-dropdown-item command="jsonl">{{ t("sessionViewer.export.jsonl") }}</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <el-button v-if="canGive() && detail.name" size="small" plain data-test="overview-give" @click="onGive"><span class="i-carbon-share mr-1" />{{ t("give.action") }}</el-button>
      </div>

      <!-- Errors / compactions index -->
      <div v-if="(summary.error_turns || []).length || (summary.compact_turns || []).length" class="card p-4 flex flex-col gap-2 kt-text-caption">
        <div class="kt-text-micro text-warm-400">{{ t("sessionViewer.overview.errors") }} / {{ t("sessionViewer.overview.compacts") }}</div>
        <div v-if="(summary.error_turns || []).length" class="flex flex-wrap gap-1.5 items-center">
          <span class="text-coral-shadow dark:text-coral-light kt-text-caption mr-1">{{ t("sessionViewer.overview.errors") }}:</span>
          <button v-for="ti in summary.error_turns" :key="`err-${ti}`" class="px-1.5 py-0.5 rounded bg-coral/10 text-coral-shadow dark:text-coral-light hover:bg-coral/20 font-mono kt-text-caption" @click="openTurn({ turn_index: ti })">#{{ ti }}</button>
        </div>
        <div v-if="(summary.compact_turns || []).length" class="flex flex-wrap gap-1.5 items-center">
          <span class="text-amber kt-text-caption mr-1">{{ t("sessionViewer.overview.compacts") }}:</span>
          <button v-for="ti in summary.compact_turns" :key="`comp-${ti}`" class="px-1.5 py-0.5 rounded bg-amber/10 text-amber-shadow dark:text-amber-light hover:bg-amber/20 font-mono kt-text-caption" @click="openTurn({ turn_index: ti })">#{{ ti }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, h, inject, onMounted, ref } from "vue"
import { useRoute, useRouter } from "vue-router"

import { formatTokens } from "@/platform/cost/usage"
import { plainLine } from "@/state/message/plainText"
import { canGive, giveSession } from "@/features/canvas/giving/giveCopy"
import { exportSession } from "@/features/history/list/exports"
import MergedSessions from "@/features/history/viewer/MergedSessions.vue"
import SessionIdentityCard from "@/features/history/viewer/tabs/SessionIdentityCard.vue"
import { useKept } from "@/state/sessions/saved/kept"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { SAVED_SESSION_TITLE } from "@/state/sessions/names/useSavedSessionTitle"
import { costIn, hasCost } from "@/platform/cost/cost"
import CostAmount from "@/platform/cost/CostAmount.vue"
import { dateText } from "@/platform/time/dateText"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const detail = useSessionDetailStore()
const title = inject(SAVED_SESSION_TITLE, null)
const router = useRouter()
const route = useRoute()

const page = ref(null)
const top = ref(0)
if (useKept(detail, "overview", { top })) onMounted(() => (page.value.scrollTop = top.value))

const summary = computed(() => detail.summary || {})
const totals = computed(() => summary.value.totals || {})
const cost = computed(() => (hasCost(totals.value) ? costIn(totals.value) : null))

const lineageDescription = computed(() => {
  const lin = summary.value.lineage
  if (!lin || typeof lin !== "object") return ""
  const fork = lin.fork
  if (fork && fork.parent_session_id) {
    const original = detail.tree?.nodes?.find((node) => node.is_parent_stub)
    const shown = { parent: plainLine(original?.title) || fork.parent_session_id, at: fork.fork_turn }
    return t(fork.fork_turn == null ? "sessionViewer.overview.lineageFrom" : "sessionViewer.overview.lineageForkedFrom", shown)
  }
  return ""
})

const STATUSES = ["running", "completed", "crashed", "error"]
const statusText = computed(() => {
  if (detail.standing) return t(`lab.history.status.${detail.standing}`)
  const status = summary.value.status
  if (status === "paused") return t("common.status.stopped")
  return STATUSES.includes(status) ? t(`sessionViewer.status.${status}`) : status || "—"
})

const statusClass = computed(() => {
  const s = detail.standing || (summary.value.status || "").toLowerCase()
  if (s === "running") return "text-aquamarine-shadow dark:text-aquamarine-light"
  if (s === "paused") return "text-warm-500"
  if (s === "shutdown") return "text-amber-shadow dark:text-amber-light"
  if (s === "crashed" || s === "error") return "text-coral-shadow dark:text-coral-light"
  return "text-warm-500"
})

function formatDate(iso) {
  if (!iso) return "—"
  try {
    return dateText(new Date(iso))
  } catch {
    return iso
  }
}

function openTurn(ht) {
  if (!ht || ht.turn_index == null) return
  detail.setTab("trace")
  router.replace({
    query: { ...route.query, tab: "trace", turn: ht.turn_index },
  })
}

function onExport(format) {
  if (!detail.name) return
  exportSession(detail.name, `export-${format}`)
}

function onGive() {
  giveSession(title?.value || detail.name, detail.name)
}

// Inline tiny presentational components.
const Field = (props, { slots }) => {
  return h("div", { class: "flex flex-col gap-0.5" }, [h("span", { class: "kt-text-micro text-warm-400" }, props.label), h("span", { class: "text-warm-700 dark:text-warm-300" }, slots.default ? slots.default() : props.value || "—")])
}
Field.props = ["label", "value"]

const Stat = (props) => {
  const toneClass = props.tone === "error" ? (Number(props.value) > 0 ? "text-coral-shadow dark:text-coral-light" : "text-warm-500") : "text-warm-700 dark:text-warm-300"
  return h("div", { class: "flex flex-col gap-0.5" }, [h("span", { class: "kt-text-micro text-warm-400" }, props.label), h("span", { class: `font-medium ${toneClass}` }, String(props.value ?? "—"))])
}
Stat.props = ["label", "value", "tone"]
</script>
