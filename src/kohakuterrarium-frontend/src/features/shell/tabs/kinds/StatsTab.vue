<template>
  <div class="kt-pane h-full overflow-y-auto bg-warm-50 dark:bg-warm-950">
    <div class="max-w-5xl mx-auto p-6 tight:p-4 space-y-6">
      <!-- Header -->
      <header class="flex items-end justify-between gap-3">
        <div class="min-w-0">
          <h1 v-if="!isCompact" class="text-2xl font-bold text-warm-800 dark:text-warm-200">{{ t("shell.stats.title") }}</h1>
          <p class="kt-text-body text-warm-500 mt-1">{{ t("shell.stats.subtitle") }}</p>
        </div>
        <button class="shrink-0 whitespace-nowrap kt-text-body px-3 py-1.5 rounded border border-warm-300 dark:border-warm-700 hover:border-iolite hover:text-iolite text-warm-600 dark:text-warm-400 flex items-center gap-1.5" :disabled="loading" @click="refreshAll">
          <span class="i-carbon-renew" :class="loading ? 'animate-spin' : ''" />
          {{ t("shell.stats.refresh") }}
        </button>
      </header>

      <!-- ── Storage ─────────────────────────────────────── -->
      <section class="card p-5">
        <h2 class="kt-text-micro uppercase tracking-wider text-warm-500 mb-3">{{ t("shell.stats.storage") }}</h2>
        <div v-if="diskLoading" class="text-warm-400 italic kt-text-body">{{ t("shell.stats.loading") }}</div>
        <div v-else class="grid grid-cols-3 lt-lg:grid-cols-2 narrow:grid-cols-2 gap-4">
          <Metric :label="t('shell.stats.savedSessions')" :value="String(disk.count ?? 0)" />
          <Metric :label="t('shell.stats.sessionData')" :value="formatBytes(disk.session_bytes ?? 0)" />
          <Metric v-if="disk.old_bytes" :label="t('shell.stats.oldFiles')" :value="formatBytes(disk.old_bytes)" />
          <Metric v-if="disk.search_bytes" :label="t('shell.stats.searchIndexes')" :value="formatBytes(disk.search_bytes)" />
          <Metric :label="t('shell.stats.generatedMedia')" :value="formatBytes(disk.artifacts_bytes ?? 0)" />
          <Metric :label="t('shell.stats.totalOnDisk')" :value="formatBytes(disk.total_bytes ?? 0)" />
          <Metric :label="t('shell.stats.oldest')" :value="formatRelative(disk.oldest_at)" />
          <Metric :label="t('shell.stats.newest')" :value="formatRelative(disk.newest_at)" />
        </div>
        <PathText v-if="disk.session_dir" class="kt-text-micro font-mono text-warm-400 mt-3" :path="disk.session_dir" />
      </section>

      <!-- ── Sessions overview ────────────────────────── -->
      <section class="card p-5">
        <h2 class="kt-text-micro uppercase tracking-wider text-warm-500 mb-3">{{ t("shell.stats.sessionsOverview") }}</h2>
        <div v-if="sessionStatsLoading" class="text-warm-400 italic kt-text-body">{{ t("shell.stats.loading") }}</div>
        <template v-else>
          <div class="grid grid-cols-4 lt-lg:grid-cols-2 narrow:grid-cols-2 gap-4" data-test="stats-recency">
            <Metric :label="t('shell.stats.last24h')" :value="String(sessionStats.by_recency?.['1d'] ?? 0)" />
            <Metric :label="t('shell.stats.last7d')" :value="String(activeWithin('1d', '7d'))" />
            <Metric :label="t('shell.stats.last30d')" :value="String(activeWithin('1d', '7d', '30d'))" />
            <Metric :label="t('shell.stats.older')" :value="String(sessionStats.by_recency?.['older'] ?? 0)" />
          </div>
          <div class="mt-4 grid grid-cols-3 lt-lg:grid-cols-1 narrow:grid-cols-1 gap-6 kt-text-caption">
            <div>
              <div class="kt-text-micro uppercase tracking-wider text-warm-500 mb-1.5">{{ t("shell.stats.byType") }}</div>
              <ul v-if="hasAny(sessionStats.by_config_type)" class="space-y-1">
                <li v-for="(n, k) in sessionStats.by_config_type" :key="k" class="flex items-center justify-between">
                  <span class="text-warm-700 dark:text-warm-300">{{ typeLabel(k) || t("shell.stats.unknown") }}</span>
                  <span class="font-mono text-warm-500">{{ n }}</span>
                </li>
              </ul>
              <div v-else class="text-warm-400 italic">{{ t("shell.stats.noData") }}</div>
            </div>
            <div>
              <div class="kt-text-micro uppercase tracking-wider text-warm-500 mb-1.5">{{ t("shell.stats.byStatus") }}</div>
              <ul v-if="hasAny(sessionStats.by_status)" class="space-y-1">
                <li v-for="(n, k) in sessionStats.by_status" :key="k" class="flex items-center justify-between">
                  <span class="text-warm-700 dark:text-warm-300">{{ savedStatus(k) }}</span>
                  <span class="font-mono text-warm-500">{{ n }}</span>
                </li>
              </ul>
              <div v-else class="text-warm-400 italic">{{ t("shell.stats.noData") }}</div>
            </div>
            <div>
              <div class="kt-text-micro uppercase tracking-wider text-warm-500 mb-1.5">{{ t("shell.stats.topAgents") }}</div>
              <ul v-if="sessionStats.agents_top?.length" class="space-y-1">
                <li v-for="[name, n] in sessionStats.agents_top" :key="name" class="flex items-center justify-between">
                  <span class="text-warm-700 dark:text-warm-300 truncate">{{ name }}</span>
                  <span class="font-mono text-warm-500">{{ n }}</span>
                </li>
              </ul>
              <div v-else class="text-warm-400 italic">{{ t("shell.stats.noData") }}</div>
            </div>
          </div>
          <div v-if="sessionStats.average_age_seconds != null" class="kt-text-micro text-warm-400 mt-4">{{ t("shell.stats.averageAge", { age: formatDuration(sessionStats.average_age_seconds) }) }}</div>
        </template>
      </section>

      <!-- ── Live activity ─────────────────────────────── -->
      <section class="card p-5">
        <h2 class="kt-text-micro uppercase tracking-wider text-warm-500 mb-3">{{ t("shell.stats.liveActivity") }}</h2>
        <div class="grid grid-cols-4 lt-lg:grid-cols-2 narrow:grid-cols-2 gap-4">
          <Metric :label="t('shell.stats.running')" :value="String(running)" />
          <Metric :label="t('shell.stats.creatures')" :value="String(creatureCount)" />
          <Metric :label="t('shell.stats.terrariums')" :value="String(terrariumCount)" />
          <Metric :label="t('shell.stats.inFlight')" :value="String(metrics.gauges?.jobs_running ?? '?')" data-test="stats-jobs" />
        </div>
      </section>

      <!-- ── Workspace ─────────────────────────────── -->
      <section class="card p-5">
        <h2 class="kt-text-micro uppercase tracking-wider text-warm-500 mb-3">{{ t("shell.stats.workspace") }}</h2>
        <div v-if="workspaceLoading" class="text-warm-400 italic kt-text-body">{{ t("shell.stats.loading") }}</div>
        <div v-else class="grid grid-cols-4 lt-lg:grid-cols-2 narrow:grid-cols-2 gap-4">
          <Metric :label="t('shell.stats.localCreatures')" :value="String(workspace.creatures)" />
          <Metric :label="t('shell.stats.localTerrariums')" :value="String(workspace.terrariums)" />
          <Metric :label="t('shell.stats.presets')" :value="String(workspace.profiles ?? '?')" />
          <Metric :label="t('shell.stats.backends')" :value="String(workspace.backends ?? '?')" />
        </div>
      </section>

      <!-- ── Providers ─────────────────────────────── -->
      <section class="card p-5">
        <h2 class="kt-text-micro uppercase tracking-wider text-warm-500 mb-3">{{ t("shell.stats.providers") }}</h2>
        <div v-if="providersLoading" class="text-warm-400 italic kt-text-body">{{ t("shell.stats.loading") }}</div>
        <div v-else-if="providers.length === 0" class="text-warm-400 italic kt-text-body py-2">{{ t("shell.stats.noProviders") }}</div>
        <ul v-else class="space-y-1.5 kt-text-body">
          <li v-for="p in providers" :key="p.name" :data-test="`stats-provider-${p.name}`" class="flex items-center gap-3 py-1 border-b border-warm-100 dark:border-warm-800/50 last:border-b-0">
            <span class="w-2 h-2 rounded-full" :class="dotForState(p.state)" />
            <span class="font-medium text-warm-700 dark:text-warm-300 w-40 truncate">{{ p.name }}</span>
            <span class="kt-text-caption text-warm-500">{{ stateLabel(p.state) }}</span>
            <span v-if="p.detail" class="kt-text-caption text-warm-400 ml-auto truncate max-w-md">
              {{ p.detail }}
            </span>
          </li>
        </ul>
      </section>

      <!-- ── MCP servers ─────────────────────────────── -->
      <section class="card p-5">
        <h2 class="kt-text-micro uppercase tracking-wider text-warm-500 mb-3">{{ t("shell.stats.mcpServers") }}</h2>
        <div v-if="mcpLoading" class="text-warm-400 italic kt-text-body">{{ t("shell.stats.loading") }}</div>
        <div v-else-if="mcp.length === 0" class="text-warm-400 italic kt-text-body py-2">{{ t("shell.stats.noMcp") }}</div>
        <ul v-else class="space-y-1 kt-text-body">
          <li v-for="m in mcp" :key="m.name" class="flex items-center gap-3 py-0.5">
            <span class="w-1.5 h-1.5 rounded-full bg-warm-400" />
            <span class="font-medium text-warm-700 dark:text-warm-300 w-40 truncate">{{ m.name }}</span>
            <span class="kt-text-caption text-warm-500">{{ m.transport ?? "—" }}</span>
            <span v-if="m.url || m.command" class="kt-text-caption text-warm-400 ml-auto font-mono truncate max-w-md">
              {{ m.url ?? m.command }}
            </span>
          </li>
        </ul>
        <div class="kt-text-micro text-warm-400 mt-3 italic">{{ t("shell.stats.mcpNote") }}</div>
      </section>

      <!-- ── System ─────────────────────────────── -->
      <section class="card p-5">
        <h2 class="kt-text-micro uppercase tracking-wider text-warm-500 mb-3">{{ t("shell.stats.system") }}</h2>
        <dl v-if="serverInfo" class="grid grid-cols-[140px_minmax(0,1fr)] tight:grid-cols-[6rem_minmax(0,1fr)] gap-x-3 gap-y-1 kt-text-body">
          <dt class="text-warm-500">{{ t("shell.stats.platform") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">{{ serverInfo.platform ?? "—" }}</dd>
          <dt class="text-warm-500">{{ t("shell.stats.workingDir") }}</dt>
          <dd class="min-w-0 font-mono kt-text-caption"><PathText :path="serverInfo.cwd ?? '—'" /></dd>
          <template v-if="serverInfo.python">
            <dt class="text-warm-500">Python</dt>
            <dd class="text-warm-700 dark:text-warm-300">{{ serverInfo.python }}</dd>
          </template>
          <template v-if="serverInfo.version">
            <dt class="text-warm-500">{{ t("shell.stats.version") }}</dt>
            <dd class="text-warm-700 dark:text-warm-300 font-mono">{{ serverInfo.version }}</dd>
          </template>
        </dl>
        <div v-else class="text-warm-400 italic kt-text-body">{{ t("shell.stats.loading") }}</div>
      </section>

      <!-- ── Process metrics: live throughput ────── -->
      <section class="card p-5">
        <div class="flex flex-wrap items-baseline justify-between gap-x-3 mb-3">
          <h2 class="kt-text-micro uppercase tracking-wider text-warm-500">{{ t("shell.stats.liveThroughput") }}</h2>
          <span class="kt-text-micro text-warm-400">{{ t("shell.stats.liveThroughputCaveat") }}</span>
        </div>
        <p v-if="metrics.not_counted?.length" class="m-0 mb-3 kt-text-caption text-warm-500" data-test="stats-not-counted">{{ t("shell.stats.notCounted", { machines: nameList(metrics.not_counted.map((node) => machineName(node, t))) }) }}</p>
        <div class="grid grid-cols-4 narrow:grid-cols-2 gap-3">
          <ThroughputRow :label="t('shell.stats.llmCalls')" :rate="rateFor('llm')" :series="metrics.rates?.llm" />
          <ThroughputRow :label="t('shell.stats.toolCalls')" :rate="rateFor('tool')" :series="metrics.rates?.tool" />
          <ThroughputRow :label="t('shell.stats.subagents')" :rate="rateFor('subagent')" :series="metrics.rates?.subagent" />
          <ThroughputRow :label="t('shell.stats.errors')" :rate="rateFor('error')" :series="metrics.rates?.error" :stroke-color="errorRate > 0 ? '#D46B6B' : '#5A4FCF'" />
        </div>
      </section>

      <!-- ── Process metrics: latency (p50 / p95 over 5 min) ────── -->
      <section class="card p-5">
        <div class="flex flex-wrap items-baseline justify-between gap-x-3 mb-3">
          <h2 class="kt-text-micro uppercase tracking-wider text-warm-500">{{ t("shell.stats.latency") }}</h2>
          <span class="kt-text-micro text-warm-400">{{ t("shell.stats.latencyWindow") }}</span>
        </div>
        <div v-if="latencyRows.length === 0" class="text-warm-400 italic kt-text-caption py-3">{{ t("shell.stats.latencyEmpty") }}</div>
        <div v-else class="overflow-x-auto">
          <table class="w-full kt-text-caption min-w-[480px]">
            <thead>
              <tr class="text-warm-500">
                <th class="text-left font-medium pb-1.5 pl-1 w-20">{{ t("shell.stats.kind") }}</th>
                <th class="text-left font-medium pb-1.5">{{ t("shell.stats.label") }}</th>
                <th class="text-right font-medium pb-1.5 w-16">n</th>
                <th class="text-right font-medium pb-1.5 w-20">p50</th>
                <th class="text-right font-medium pb-1.5 w-20 pr-1">p95</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in latencyRows" :key="`${row.kind}|${row.label}`" class="border-t border-warm-100 dark:border-warm-800/50">
                <td class="pl-1 py-1 text-warm-500 uppercase kt-text-micro tracking-wider">{{ t(`shell.stats.kindOf.${row.kind}`) }}</td>
                <td class="font-mono truncate text-warm-700 dark:text-warm-300" :title="row.label">{{ row.label }}</td>
                <td class="text-right text-warm-500 font-mono">{{ row.n }}</td>
                <td class="text-right font-mono text-warm-700 dark:text-warm-300">{{ fmtMs(row.p50) }}</td>
                <td class="text-right font-mono pr-1" :class="row.p95 > 5000 ? 'text-coral' : row.p95 > 1500 ? 'text-amber' : 'text-warm-700 dark:text-warm-300'">{{ fmtMs(row.p95) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- ── Process metrics: tokens ────── -->
      <section class="card p-5">
        <div class="flex flex-wrap items-baseline justify-between gap-x-3 mb-3">
          <h2 class="kt-text-micro uppercase tracking-wider text-warm-500">{{ t("shell.stats.tokens") }}</h2>
          <span class="kt-text-micro text-warm-400">{{ t("shell.stats.tokensSinceUptime", { uptime: fmtUptime(uptime) }) }}</span>
        </div>
        <div v-if="tokenRows.length === 0" class="text-warm-400 italic kt-text-caption py-3">{{ t("shell.stats.tokensEmpty") }}</div>
        <div v-else class="overflow-x-auto">
          <table class="w-full kt-text-caption min-w-[480px]">
            <thead>
              <tr class="text-warm-500">
                <th class="text-left font-medium pb-1.5 pl-1">{{ t("shell.stats.providerModel") }}</th>
                <th class="text-right font-medium pb-1.5 w-24">{{ t("shell.stats.prompt") }}</th>
                <th class="text-right font-medium pb-1.5 w-24">{{ t("shell.stats.completion") }}</th>
                <th class="text-right font-medium pb-1.5 w-24">{{ t("shell.stats.cacheRw") }}</th>
                <th class="text-right font-medium pb-1.5 w-24 pr-1">{{ t("shell.stats.cost") }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in tokenRows" :key="row.label" class="border-t border-warm-100 dark:border-warm-800/50">
                <td class="pl-1 py-1 font-mono text-warm-700 dark:text-warm-300 truncate">{{ row.label }}</td>
                <td class="text-right font-mono text-warm-700 dark:text-warm-300">{{ formatNum(row.prompt) }}</td>
                <td class="text-right font-mono text-warm-700 dark:text-warm-300">{{ formatNum(row.completion) }}</td>
                <td class="text-right font-mono text-warm-500">{{ formatNum(row.cache_read) }} / {{ formatNum(row.cache_write) }}</td>
                <td class="text-right font-mono text-warm-700 dark:text-warm-300 pr-1"><CostShort :record="row.cost" /></td>
              </tr>
            </tbody>
          </table>
          <div class="mt-3 flex justify-end gap-3 kt-text-body" data-test="stats-cost">
            <span class="text-warm-500">{{ t("shell.stats.cost") }}</span>
            <CostAmount class="text-right pr-1" :cost="totalCost" />
          </div>
        </div>
      </section>

      <!-- ── Process metrics: errors ────── -->
      <section v-if="errorRows.length > 0" class="card p-5">
        <div class="flex flex-wrap items-baseline justify-between gap-x-3 mb-3">
          <h2 class="kt-text-micro uppercase tracking-wider text-warm-500">{{ t("shell.stats.errorsTitle") }}</h2>
          <span class="kt-text-micro text-warm-400">{{ t("shell.stats.errorsAccumulated") }}</span>
        </div>
        <div class="flex flex-wrap gap-2">
          <div v-for="row in errorRows" :key="row.source" class="flex items-baseline gap-1.5 px-2 py-1 rounded bg-coral/10 dark:bg-coral/15 text-coral-shadow dark:text-coral-light kt-text-caption">
            <span class="kt-text-micro uppercase tracking-wider opacity-80">{{ row.source }}</span>
            <span class="font-mono font-semibold">{{ row.count }}</span>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, h, onMounted, onUnmounted, ref } from "vue"

import Metric from "@/design/Metric.vue"
import PathText from "@/design/PathText.vue"
import Sparkline from "@/design/Sparkline.vue"
import { machineName } from "@/features/cluster/machineName"
import { useInstancesStore } from "@/features/shell/store/instances"
import { configAPI, settingsAPI, statsAPI } from "@/platform/api/api"
import { costIn, sumCosts } from "@/platform/cost/cost"
import CostAmount from "@/platform/cost/CostAmount.vue"
import CostShort from "@/platform/cost/CostShort.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { nameList } from "@/platform/i18n/nameList"
import { useNow } from "@/platform/time/useNow"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const LOOK_MS = 5000

const { t } = useI18n()
const { isCompact } = useDensity()

// Inline row component for the throughput strip — keeps the scroll
// state of the Stats tab predictable. Defined here rather than as a
// separate file because it has no other consumer.
const ThroughputRow = (props) =>
  h("div", { class: "flex flex-col gap-0.5" }, [
    h("div", { class: "flex items-baseline justify-between" }, [h("span", { class: "kt-text-micro uppercase tracking-wider text-warm-500" }, props.label), h("span", { class: "font-mono kt-text-body text-warm-800 dark:text-warm-200" }, props.rate.toFixed(0) + "/m")]),
    h(Sparkline, {
      values: props.series ?? [],
      width: 160,
      height: 22,
      strokeColor: props.strokeColor,
      fillColor: props.strokeColor,
    }),
  ])
ThroughputRow.props = ["label", "rate", "series", "strokeColor"]

defineProps({ tab: { type: Object, required: true } })

const instances = useInstancesStore()

// ── Storage ─────────────────────────────────────────────────────
const disk = ref({})
const diskLoading = ref(true)

async function loadDisk() {
  diskLoading.value = true
  try {
    disk.value = await statsAPI.diskUsage()
  } catch {
    disk.value = {}
  } finally {
    diskLoading.value = false
  }
}

// ── Session stats ──────────────────────────────────────────────
const CONFIG_TYPES = { agent: "common.agent", creature: "graph.quickAdd.creature", terrarium: "common.terrarium" }
const typeLabel = (type) => (type in CONFIG_TYPES ? t(CONFIG_TYPES[type]) : type)
const sessionStats = ref({})
const sessionStatsLoading = ref(true)

/** Sessions active within the time of all `buckets`, which each count only their own part. */
function activeWithin(...buckets) {
  return buckets.reduce((sum, bucket) => sum + (sessionStats.value.by_recency?.[bucket] ?? 0), 0)
}

const STATUSES = ["running", "paused", "completed", "crashed", "error"]
function savedStatus(status) {
  if (STATUSES.includes(status)) return t(`sessionViewer.status.${status}`)
  if (status === "shutdown" || status === "away") return t(`lab.history.status.${status}`)
  return status && status !== "unknown" ? status : t("shell.stats.unknown")
}

async function loadSessionStats() {
  sessionStatsLoading.value = true
  try {
    sessionStats.value = await statsAPI.sessionStats()
  } catch {
    sessionStats.value = {}
  } finally {
    sessionStatsLoading.value = false
  }
}

// ── Workspace ──────────────────────────────────────────────────
const workspace = ref({ creatures: 0, terrariums: 0 })
const workspaceLoading = ref(true)

async function loadWorkspace() {
  workspaceLoading.value = true
  try {
    const [creatures, terrariums, profiles, backends] = await Promise.all([configAPI.listCreatures().catch(() => []), configAPI.listTerrariums().catch(() => []), settingsAPI.getProfiles().catch(() => null), settingsAPI.getBackends().catch(() => null)])
    workspace.value = {
      creatures: Array.isArray(creatures) ? creatures.length : 0,
      terrariums: Array.isArray(terrariums) ? terrariums.length : 0,
      profiles: _countList(profiles, "profiles"),
      backends: _countList(backends, "backends"),
    }
  } finally {
    workspaceLoading.value = false
  }
}

function _countList(resp, key) {
  if (Array.isArray(resp)) return resp.length
  if (resp && Array.isArray(resp[key])) return resp[key].length
  return 0
}

// ── Providers ───────────────────────────────────────────────────
const providers = ref([])
const providersLoading = ref(true)

async function loadProviders() {
  providersLoading.value = true
  try {
    const [backendsResp, keysResp, codexStatus] = await Promise.all([settingsAPI.getBackends(), settingsAPI.getKeys(), settingsAPI.getCodexStatus().catch(() => null)])
    const backendList = Array.isArray(backendsResp) ? backendsResp : (backendsResp?.backends ?? [])
    const keysList = Array.isArray(keysResp) ? keysResp : (keysResp?.providers ?? keysResp?.keys ?? [])
    const keyByProvider = new Map(keysList.map((k) => [k.provider ?? k.name, k]))

    providers.value = backendList.map((b) => {
      const name = b.name ?? b.provider
      const key = keyByProvider.get(name)
      const envName = b.api_key_env || key?.env_var
      const isCodex = (b.backend_type ?? "").toLowerCase() === "codex"
      const byLogin = b.backend_type === "grok-subscription"
      let state = "unconfigured"
      let detail = ""
      if (isCodex) {
        if (codexStatus?.authenticated) {
          state = "ok"
          detail = codexStatus?.expires_in ? `OAuth · ${codexStatus.expires_in}` : t("shell.stats.oauthSignedIn")
        } else {
          state = "unconfigured"
          detail = t("shell.stats.oauthRequired")
        }
      } else if (b.available || key?.has_key || key?.available) {
        state = "ok"
        detail = key?.masked_key ? t("shell.stats.keyIs", { key: key.masked_key }) : envName ? t("shell.stats.envIs", { name: envName }) : t(byLogin ? "shell.stats.oauthSignedIn" : "shell.stats.keySet")
      } else {
        state = "unconfigured"
        detail = envName ? t("shell.stats.setEnv", { name: envName }) : t(byLogin ? "shell.stats.oauthRequired" : "shell.stats.noKey")
      }
      return { name, state, detail, backend_type: b.backend_type }
    })
  } catch {
    providers.value = []
  } finally {
    providersLoading.value = false
  }
}

// ── MCP ─────────────────────────────────────────────────────────
const mcp = ref([])
const mcpLoading = ref(true)

async function loadMcp() {
  mcpLoading.value = true
  try {
    const resp = await settingsAPI.listMCP()
    const list = Array.isArray(resp) ? resp : (resp?.servers ?? resp?.items ?? [])
    mcp.value = Array.isArray(list) ? list : []
  } catch {
    mcp.value = []
  } finally {
    mcpLoading.value = false
  }
}

// ── System info ────────────────────────────────────────────────
const serverInfo = ref(null)

async function loadServerInfo() {
  try {
    serverInfo.value = await configAPI.getServerInfo()
  } catch {
    serverInfo.value = null
  }
}

// ── Live activity (derived) ─────────────────────────────────────
const running = computed(() => instances.list.filter((i) => i.status === "running").length)
const creatureCount = computed(() => instances.list.filter((i) => i.type === "creature").length)
const terrariumCount = computed(() => instances.list.filter((i) => i.type === "terrarium").length)

// ── Process metrics ─────────────────────────────────────────────
const metrics = ref({})
const metricsAt = ref(0)
const now = useNow(LOOK_MS)
const uptime = computed(() => metrics.value.uptime_s && Math.floor(metrics.value.uptime_s + Math.max(0, now.value - metricsAt.value) / 1000))

async function loadMetrics() {
  try {
    metrics.value = await statsAPI.metrics()
    metricsAt.value = Date.now()
    return true
  } catch {
    // Soft-fail — keep stale data if a poll fails so the UI doesn't
    // flicker between numbers and "Loading…" on a transient blip.
    return false
  }
}

const errorRate = computed(() => rateFor("error"))

function rateFor(kind) {
  // 5 s buckets × last 12 buckets = 1 minute window. Multiply count
  // by 60 / 60 to express per-minute (already 1-minute window). The
  // sparkline shows the full 5-min ring; the headline number is the
  // current 1-minute rate so the user feels what's happening *now*.
  const series = metrics.value?.rates?.[kind] || []
  const last12 = series.slice(-12)
  return last12.reduce((a, b) => a + (Number(b) || 0), 0)
}

const latencyRows = computed(() => {
  const out = []
  const hist = metrics.value?.histograms || {}
  const push = (kind, name, key) => {
    const buckets = hist[name]?.[key]?.["5m"]
    if (!buckets || buckets.n === 0) return
    out.push({
      kind,
      label: key.replace(/\|/g, " · "),
      n: buckets.n,
      p50: buckets.p50_ms,
      p95: buckets.p95_ms,
      p99: buckets.p99_ms,
    })
  }
  for (const k of Object.keys(hist.llm_response_ms || {})) push("LLM", "llm_response_ms", k)
  for (const k of Object.keys(hist.tool_exec_ms || {})) push("Tool", "tool_exec_ms", k)
  for (const k of Object.keys(hist.subagent_duration_ms || {})) push("Sub", "subagent_duration_ms", k)
  for (const k of Object.keys(hist.plugin_hook_ms || {})) push("Plugin", "plugin_hook_ms", k)
  // Sort by p95 desc so the slowest things bubble to the top.
  out.sort((a, b) => b.p95 - a.p95)
  return out
})

const tokenRows = computed(() => {
  const tokens = metrics.value?.counters?.tokens_total || {}
  const grouped = {}
  const rowOf = (provider, model) => (grouped[`${provider}/${model}`] ??= { label: `${provider}/${model}`, prompt: 0, completion: 0, cache_read: 0, cache_write: 0 })
  for (const [labels, count] of Object.entries(tokens)) {
    const [provider, model, kind] = labels.split("|")
    const row = rowOf(provider, model)
    if (kind in row) row[kind] = count
  }
  const costs = {}
  for (const [labels, value] of Object.entries(metrics.value?.counters?.cost_total || {})) {
    const [provider, model, field] = labels.split("|")
    const key = rowOf(provider, model).label
    costs[key] = { ...costs[key], [field]: value }
  }
  for (const row of Object.values(grouped)) {
    row.cost = costIn(costs[row.label], row.prompt + row.completion)
    // Without any known price there is no amount to show.
    if ((row.cost.unpriced_tokens || row.cost.unpriced_media) && !row.cost.cost_usd) row.cost.cost_usd = null
  }
  return Object.values(grouped).sort((a, b) => b.prompt + b.completion - (a.prompt + a.completion))
})

const totalCost = computed(() => sumCosts(tokenRows.value.map((row) => row.cost)))

const errorRows = computed(() => {
  const errors = metrics.value?.counters?.errors_total || {}
  return Object.entries(errors)
    .map(([source, count]) => ({ source, count }))
    .filter((r) => r.count > 0)
    .sort((a, b) => b.count - a.count)
})

function fmtMs(ms) {
  if (!ms) return "—"
  if (ms < 1000) return `${ms.toFixed(0)}ms`
  return `${(ms / 1000).toFixed(2)}s`
}

function fmtUptime(seconds) {
  if (!seconds) return "—"
  if (seconds < 60) return `${seconds}s`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h`
  return `${Math.floor(seconds / 86400)}d`
}

// ── Lifecycle ───────────────────────────────────────────────────
const loading = computed(() => diskLoading.value || providersLoading.value || mcpLoading.value || sessionStatsLoading.value || workspaceLoading.value)

const pollers = [createChangePoller("metrics", loadMetrics, LOOK_MS), createChangePoller("open_sessions", loadSessionStats, LOOK_MS)]

async function refreshAll() {
  await Promise.all([loadDisk(), loadSessionStats(), loadProviders(), loadMcp(), loadWorkspace(), loadServerInfo(), loadMetrics(), instances.fetchAll()])
}

onMounted(() => {
  refreshAll()
  instances.startPolling()
  for (const poller of pollers) poller.start()
})

onUnmounted(() => {
  instances.stopPolling()
  for (const poller of pollers) poller.stop()
})

// ── Formatting helpers ──────────────────────────────────────────
function formatBytes(b) {
  if (!b) return "0 B"
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(0)} KB`
  if (b < 1024 * 1024 * 1024) return `${(b / 1024 / 1024).toFixed(1)} MB`
  return `${(b / 1024 / 1024 / 1024).toFixed(2)} GB`
}

function formatNum(n) {
  if (!n) return "0"
  if (n < 1000) return String(n)
  if (n < 1_000_000) return (n / 1000).toFixed(1) + "k"
  return (n / 1_000_000).toFixed(2) + "M"
}

function formatRelative(ts) {
  if (!ts) return "—"
  const ms = Date.now() - ts * 1000
  if (ms < 60_000) return t("shell.stats.justNow")
  const m = Math.floor(ms / 60_000)
  if (m < 60) return t("shell.stats.minutesAgo", { n: m })
  const h = Math.floor(m / 60)
  if (h < 24) return t("shell.stats.hoursAgo", { n: h })
  const d = Math.floor(h / 24)
  return t("shell.stats.daysAgo", { n: d })
}

function formatDuration(seconds) {
  if (!seconds) return "0s"
  const m = Math.floor(seconds / 60)
  if (m < 60) return `${m}m`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}h`
  const d = Math.floor(h / 24)
  return `${d}d ${h % 24}h`
}

function dotForState(state) {
  return (
    {
      ok: "bg-aquamarine",
      warning: "bg-amber",
      error: "bg-coral",
      unconfigured: "bg-warm-400",
    }[state] || "bg-warm-400"
  )
}

const PROVIDER_STATES = ["ok", "warning", "error", "unconfigured"]

function stateLabel(state) {
  return PROVIDER_STATES.includes(state) ? t(`shell.stats.state.${state}`) : state
}

const hasAny = (counts) => Object.keys(counts ?? {}).length > 0
</script>
