<template>
  <div class="h-full min-h-0 overflow-hidden flex flex-col gap-3 p-4 tight:px-0">
    <!-- Search bar + filters -->
    <div class="flex flex-wrap items-center gap-2">
      <el-input v-model="query" :placeholder="t('sessionViewer.find.placeholder')" size="small" clearable style="flex: 1; min-width: 180px" @keydown.enter="runSearch" @clear="onClear">
        <template #prefix><div class="i-carbon-search" /></template>
      </el-input>
      <el-select v-model="mode" :aria-label="t('sessionViewer.find.search')" size="small" style="width: 120px">
        <el-option value="auto" :label="t('sessionViewer.find.mode.auto')" />
        <el-option value="fts" :label="t('sessionViewer.find.mode.fts')" />
        <el-option value="semantic" :label="t('sessionViewer.find.mode.semantic')" />
        <el-option value="hybrid" :label="t('sessionViewer.find.mode.hybrid')" />
      </el-select>
      <el-select v-if="agents.length > 1" v-model="agent" :aria-label="t('sessionViewer.find.allAgents')" size="small" clearable style="width: 140px" :placeholder="t('sessionViewer.find.allAgents')">
        <el-option v-for="a in agents" :key="a" :value="a" :label="detail.labelOf(a)" />
      </el-select>
      <el-button size="small" type="primary" :loading="loading" :disabled="!query.trim()" @click="runSearch">{{ t("sessionViewer.find.search") }}</el-button>
    </div>

    <!-- Type chips -->
    <div class="flex items-center gap-1 flex-wrap kt-text-caption">
      <span class="text-warm-400 mr-1">{{ t("sessionViewer.trace.filters.types") }}:</span>
      <button v-for="(_, chip) in TYPE_CHIPS" :key="chip" type="button" class="kt-choice" :aria-pressed="activeChip === chip" @click="toggleChip(chip)">{{ t(`sessionViewer.type.${chip}`) }}</button>
    </div>

    <!-- Empty-state banner: Semantic/Hybrid on an un-indexed session -->
    <div v-if="needsIndex" class="card p-3 flex items-center gap-3 kt-text-caption border-iolite/30 bg-iolite/5">
      <span class="i-carbon-information text-iolite shrink-0" />
      <div class="flex-1">
        <p class="text-warm-700 dark:text-warm-300">{{ t("sessionViewer.find.noIndex") }}</p>
      </div>
      <el-button type="primary" size="small" :disabled="!detail.name" @click="openBuildModal">{{ t("sessionViewer.find.buildEmbeddings") }}</el-button>
    </div>

    <!-- Results -->
    <div ref="list" class="flex-1 min-h-0 overflow-y-auto" @scroll.passive="top = list.scrollTop">
      <SearchReading :reading="reading" :meaning="meaning" :words-only="wordsOnly" :found="!!results.length" class="pb-2" />
      <div v-if="error" class="card p-4 text-coral-shadow dark:text-coral-light kt-text-body">{{ t("sessionViewer.find.failed") }}: {{ error }}</div>
      <template v-else-if="(reading !== null || meaning !== null) && !results.length" />
      <div v-else-if="loading && !results.length" class="card p-4 text-secondary kt-text-body">{{ t("common.loading") }}</div>
      <div v-else-if="!results.length" class="card p-4 text-secondary kt-text-body">{{ searched ? t("sessionViewer.find.empty") : t("sessionViewer.find.hint") }}</div>

      <div v-else class="flex flex-col gap-2">
        <div class="kt-text-caption text-warm-400">{{ t("sessionViewer.find.foundN", { n: filteredResults.length }) }}</div>
        <div v-for="r in filteredResults" :key="`${r.agent || ''}-${r.round}-${r.block}`" class="relative card">
          <button type="button" class="w-full text-left border-0 bg-transparent p-2 rounded-lg flex flex-col gap-1 enabled:hover:bg-warm-50 dark:enabled:hover:bg-warm-800/40 transition-colors" :disabled="!inChat(r) && r.round == null" data-test="find-result" @click="open(r)">
            <div class="flex items-center gap-2 kt-text-caption text-warm-400 font-mono">
              <span v-if="r.agent">{{ detail.labelOf(r.agent) }}</span>
              <span v-if="r.block_type" :class="badgeClass(r.block_type)">{{ r.block_type }}</span>
              <span v-if="r.tool_name">{{ t("sessionViewer.find.inTool", { name: r.tool_name }) }}</span>
              <span v-if="r.channel">{{ t("sessionViewer.find.inChannel", { name: r.channel }) }}</span>
              <span v-if="r.round != null" class="ml-auto" :class="inChat(r) ? 'pr-7' : ''">{{ t("sessionViewer.turn", { n: r.round }) }}</span>
            </div>
            <SaidHere class="kt-text-body text-warm-700 dark:text-warm-300 line-clamp-3" :text="partOf(r.content)" :search="asked" />
          </button>
          <span v-if="inChat(r) && r.round != null" class="absolute top-1 right-1"
            ><button type="button" class="kt-tap-around w-6 h-6 flex items-center justify-center rounded border-0 bg-transparent kt-text-body text-warm-400 hover:text-iolite hover:bg-iolite/10" :title="t('sessionViewer.find.trace')" :aria-label="t('sessionViewer.find.trace')" data-test="find-trace" @click="openTurn(r)"><span class="i-carbon-chart-line" /></button
          ></span>
        </div>
      </div>
    </div>
    <BuildEmbeddingsModal v-if="detail.name" v-model="buildModalOpen" :session-name="detail.name" :rebuild="false" @completed="onIndexBuilt" />
  </div>
</template>

<script setup>
import { computed, onActivated, onDeactivated, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"

import { useChatStore } from "@/features/chat/store/chat"
import SaidHere from "@/features/history/list/SaidHere.vue"
import { wordsOf } from "@/features/history/list/searchedWords"
import SearchReading from "@/features/history/search/SearchReading.vue"
import { useHistorySearch } from "@/features/history/search/useHistorySearch"
import BuildEmbeddingsModal from "@/features/history/search/BuildEmbeddingsModal.vue"
import { useKept } from "@/state/sessions/saved/kept"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { useTabsStore } from "@/state/tabs/tabs"
import { sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { extractTextPreview } from "@/state/message/multimodal"

// The words the shown results were searched by.
const asked = ref("")
const BEFORE = 80

/** The text of a result, a string or a list of parts, from shortly before the first word. */
function partOf(content) {
  const text = extractTextPreview(content, 50000)
  const places = wordsOf(asked.value).map((word) => text.toLowerCase().indexOf(word.toLowerCase()))
  const first = Math.min(...places.filter((at) => at >= 0))
  const from = Number.isFinite(first) && first > 2 * BEFORE ? text.indexOf(" ", first - BEFORE) + 1 : 0
  return (from ? "…" : "") + text.slice(from, from + 600)
}

const { t } = useI18n()
const detail = useSessionDetailStore()
const router = useRouter()
const route = useRoute()

// The event types each chip asks for.
const TYPE_CHIPS = {
  user: ["user"],
  text: ["text"],
  tool: ["tool_call", "tool_result"],
  subagent: ["subagent"],
  channel: ["channel"],
  trigger: ["trigger"],
}

const query = ref("")
// Where the results were scrolled to: a page that is taken off the screen forgets it.
const list = ref(null)
let top = 0
const mode = ref("auto")
const agent = ref("")
const activeChip = ref("")
const hasIndex = ref(false)
const buildModalOpen = ref(false)
const search = useHistorySearch(() => detail.name)
const { results, loading, error, searched, reading, meaning, wordsOnly } = search
let isBack = useKept(detail, "find", { query, mode, agent, activeChip, asked, results, searched })

const agents = computed(() => detail.agents || [])

const needsIndex = computed(() => {
  // Only nag the user when the chosen mode requires vectors AND we know
  // the index is missing. ``auto`` falls back to FTS, so it's tolerant.
  return ["semantic", "hybrid"].includes(mode.value) && !hasIndex.value
})

async function refreshIndexStatus() {
  if (!detail.name) {
    hasIndex.value = false
    return
  }
  try {
    const s = await sessionAPI.getIndexStatus(detail.name)
    hasIndex.value = !!s.indexed
  } catch {
    hasIndex.value = false
  }
}

function openBuildModal() {
  buildModalOpen.value = true
}

function onIndexBuilt() {
  hasIndex.value = true
  // Re-run the search if the user had one queued.
  if (query.value.trim()) runSearch()
}

const filteredResults = computed(() => {
  // An older server ignores the types it is asked for.
  const types = TYPE_CHIPS[activeChip.value]
  return types ? results.value.filter((r) => types.includes(r.block_type)) : results.value
})

function toggleChip(chip) {
  activeChip.value = activeChip.value === chip ? "" : chip
  if (searched.value) runSearch()
}

function badgeClass(type) {
  const t2 = String(type || "").toLowerCase()
  if (t2.includes("error")) return "text-coral-shadow dark:text-coral-light"
  if (t2.includes("tool")) return "text-amber"
  if (t2.includes("subagent")) return "text-iolite"
  return "text-warm-500"
}

function runSearch() {
  asked.value = query.value.trim()
  return search.run({
    q: query.value.trim(),
    mode: mode.value,
    k: 50,
    agent: agent.value || null,
    types: TYPE_CHIPS[activeChip.value],
  })
}

function onClear() {
  search.reset()
  search.prepare()
}

/** Whether the creature of a result has a conversation in this session. */
const inChat = (r) => Boolean(r.agent) && (detail.targets || []).includes(r.agent)

/** Show the place in the conversation; of who has none, its turn in the trace. */
function open(r) {
  if (!inChat(r)) return openTurn(r)
  const said = { turn: r.round, text: extractTextPreview(r.content, 50000), tool: r.tool_name || "", words: wordsOf(asked.value) }
  useChatStore(`session:${detail.name}`).landing = { tab: r.agent, said }
  detail.setTab("conv")
  router.replace({ query: { ...route.query, tab: "conv", turn: undefined } })
}

function openTurn(r) {
  if (r.round == null) return
  if (r.agent) detail.showTrace(r.agent)
  else detail.setTab("trace")
  router.replace({ query: { ...route.query, tab: "trace", turn: r.round } })
}

let away = false
onDeactivated(() => {
  away = true
  if (!searched.value) search.reset()
})
onActivated(() => {
  if (list.value) list.value.scrollTop = top
  if (!away) return
  away = false
  if (!searched.value) search.prepare()
  refreshIndexStatus()
})

// Reset on session switch.
watch(
  () => detail.name,
  () => {
    if (!isBack) {
      search.reset()
      query.value = ""
      top = 0
    }
    isBack = false
    if (away) return
    search.prepare()
    refreshIndexStatus()
  },
  { immediate: true },
)

// The words the session was found by are searched for at once.
const openTabs = useTabsStore()
const tabId = computed(() => `session:${detail.name}`)
watch(
  () => openTabs.byId[tabId.value]?.search,
  (words) => {
    if (!words) return
    query.value = openTabs.takeSearch(tabId.value)
    runSearch()
  },
  { immediate: true },
)
</script>
