<template>
  <div class="h-full min-h-0 overflow-hidden flex flex-col gap-3 p-4 max-sm:px-0">
    <!-- Search bar + filters -->
    <div class="flex flex-wrap items-center gap-2">
      <el-input v-model="query" :placeholder="t('sessionViewer.find.placeholder')" size="small" clearable style="flex: 1; min-width: 180px" @keydown.enter="runSearch" @clear="onClear">
        <template #prefix><div class="i-carbon-search" /></template>
      </el-input>
      <el-select v-model="mode" size="small" style="width: 120px">
        <el-option value="auto" :label="t('sessionViewer.find.mode.auto')" />
        <el-option value="fts" :label="t('sessionViewer.find.mode.fts')" />
        <el-option value="semantic" :label="t('sessionViewer.find.mode.semantic')" />
        <el-option value="hybrid" :label="t('sessionViewer.find.mode.hybrid')" />
      </el-select>
      <el-select v-if="agents.length > 1" v-model="agent" size="small" clearable style="width: 140px" :placeholder="t('sessionViewer.find.allAgents')">
        <el-option v-for="a in agents" :key="a" :value="a" :label="a" />
      </el-select>
      <el-button size="small" type="primary" :loading="loading" :disabled="!query.trim()" @click="runSearch">{{ t("sessionViewer.find.search") }}</el-button>
    </div>

    <!-- Type chips -->
    <div class="flex items-center gap-1 flex-wrap text-[11px]">
      <span class="text-warm-400 mr-1">{{ t("sessionViewer.trace.filters.types") }}:</span>
      <button v-for="(_, chip) in TYPE_CHIPS" :key="chip" class="px-1.5 py-0.5 rounded border" :class="activeChip === chip ? 'border-iolite bg-iolite/10 text-iolite' : 'border-warm-300 dark:border-warm-700 text-warm-500 hover:text-warm-700'" @click="toggleChip(chip)">{{ t(`sessionViewer.type.${chip}`) }}</button>
    </div>

    <!-- Empty-state banner: Semantic/Hybrid on an un-indexed session -->
    <div v-if="needsIndex" class="card p-3 flex items-center gap-3 text-[12px] border-iolite/30 bg-iolite/5">
      <span class="i-carbon-information text-iolite shrink-0" />
      <div class="flex-1">
        <p class="text-warm-700 dark:text-warm-300">{{ t("sessionViewer.find.noIndex") }}</p>
      </div>
      <el-button type="primary" size="small" :disabled="!detail.name" @click="openBuildModal">{{ t("sessionViewer.find.buildEmbeddings") }}</el-button>
    </div>

    <!-- Results -->
    <div class="flex-1 min-h-0 overflow-y-auto">
      <div v-if="error" class="card p-4 text-coral-shadow dark:text-coral-light text-sm">{{ error }}</div>
      <div v-else-if="loading && !results.length" class="card p-4 text-secondary text-sm">{{ t("common.loading") }}</div>
      <div v-else-if="!results.length" class="card p-4 text-secondary text-sm">{{ submitted ? t("sessionViewer.find.empty") : t("sessionViewer.find.hint") }}</div>

      <div v-else class="flex flex-col gap-2">
        <div class="text-[11px] text-warm-400">{{ t("sessionViewer.find.foundN", { n: filteredResults.length }) }}</div>
        <button v-for="r in filteredResults" :key="`${r.agent || ''}-${r.round}-${r.block}`" class="text-left card p-2 flex flex-col gap-1 enabled:hover:bg-warm-50 dark:enabled:hover:bg-warm-800/40 transition-colors" :disabled="r.round == null" @click="openTurn(r)">
          <div class="flex items-center gap-2 text-[11px] text-warm-400 font-mono">
            <span v-if="r.agent">{{ r.agent }}</span>
            <span v-if="r.block_type" :class="badgeClass(r.block_type)">{{ r.block_type }}</span>
            <span v-if="r.tool_name">{{ t("sessionViewer.find.inTool", { name: r.tool_name }) }}</span>
            <span v-if="r.channel">{{ t("sessionViewer.find.inChannel", { name: r.channel }) }}</span>
            <span v-if="r.round != null" class="ml-auto">{{ t("sessionViewer.turn", { n: r.round }) }}</span>
          </div>
          <div class="text-[12px] text-warm-700 dark:text-warm-300 whitespace-pre-wrap break-words line-clamp-3">{{ formatContent(r.content) }}</div>
        </button>
      </div>
    </div>
    <BuildEmbeddingsModal v-if="detail.name" v-model="buildModalOpen" :session-name="detail.name" :rebuild="false" @completed="onIndexBuilt" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"

import BuildEmbeddingsModal from "@/features/history/viewer/modals/BuildEmbeddingsModal.vue"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { extractTextPreview } from "@/features/chat/message/multimodal"

function formatContent(c) {
  // Search hits sometimes carry multi-modal ``content`` as a list of
  // parts; flatten so we never render ``[object Object]`` or a base64
  // image blob in the result row.
  return extractTextPreview(c, 600)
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
const mode = ref("auto")
const agent = ref("")
const activeChip = ref("")
const loading = ref(false)
const error = ref("")
const submitted = ref(false)
const results = ref([])
const hasIndex = ref(false)
const buildModalOpen = ref(false)
// The latest search; answers to earlier ones are dropped.
let searches = 0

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
  if (submitted.value) runSearch()
}

function badgeClass(type) {
  const t2 = String(type || "").toLowerCase()
  if (t2.includes("error")) return "text-coral-shadow dark:text-coral-light"
  if (t2.includes("tool")) return "text-amber"
  if (t2.includes("subagent")) return "text-iolite"
  return "text-warm-500"
}

async function runSearch() {
  const q = query.value.trim()
  if (!q || !detail.name) return
  const mine = ++searches
  loading.value = true
  submitted.value = true
  error.value = ""
  try {
    const data = await sessionAPI.searchHistory(detail.name, {
      q,
      mode: mode.value,
      k: 50,
      agent: agent.value || null,
      types: TYPE_CHIPS[activeChip.value],
    })
    if (mine === searches) results.value = data.results || []
  } catch (e) {
    if (mine !== searches) return
    error.value = `${t("sessionViewer.find.failed")}: ${e?.message || e}`
    results.value = []
  } finally {
    if (mine === searches) loading.value = false
  }
}

function onClear() {
  searches++
  loading.value = false
  results.value = []
  submitted.value = false
  error.value = ""
}

function openTurn(r) {
  if (r.round == null) return
  detail.setTab("trace")
  router.replace({ query: { ...route.query, tab: "trace", turn: r.round } })
}

// Reset on session switch.
watch(
  () => detail.name,
  () => {
    onClear()
    query.value = ""
    refreshIndexStatus()
  },
  { immediate: true },
)
</script>
