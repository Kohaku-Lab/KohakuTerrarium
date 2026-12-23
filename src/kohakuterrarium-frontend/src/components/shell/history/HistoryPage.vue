<template>
  <div class="history-page kt-tap kt-v2 kt-v2-canvas h-full overflow-y-auto" data-test="history">
    <div class="max-w-5xl mx-auto px-4 sm:px-6 py-5 flex flex-col gap-3">
      <header v-if="!isCompact || cluster.showPickers" class="flex items-center gap-3 flex-wrap">
        <h1 v-if="!isCompact" class="text-lg font-semibold text-warm-800 dark:text-warm-100">{{ t("lab.history.title") }}</h1>
        <span v-if="total" class="text-xs font-mono text-warm-500">{{ total }}</span>
        <span class="flex-1" />
        <label v-if="cluster.showPickers" class="flex items-center gap-2 text-xs text-warm-500">
          {{ t("lab.history.resumeOn") }}
          <el-select v-model="resumeOn" :placeholder="t('lab.history.lastRan')" size="small" class="!w-40" data-test="history-resume-on">
            <el-option value="" :label="t('lab.history.lastRan')" />
            <el-option v-for="s in cluster.sites" :key="s.nodeId" :value="s.nodeId" :label="s.isHost ? t('cluster.site.host') : s.nodeId" />
          </el-select>
        </label>
        <button v-if="!isCompact" type="button" :class="GHOST" :disabled="loading" :title="t('lab.history.refresh')" data-test="history-refresh" @click="fetchSessions(true)"><span class="i-carbon-renew" :class="loading ? 'animate-spin' : ''" /></button>
      </header>

      <div class="flex items-center gap-2 flex-wrap">
        <div class="kt-v2-edge kt-v2-card !rounded-lg flex items-center gap-2 px-3 h-9 flex-1 min-w-56">
          <span class="i-carbon-search text-warm-400" />
          <input v-model="search" class="flex-1 min-w-0 bg-transparent border-none outline-none text-sm text-warm-800 dark:text-warm-100 placeholder-warm-400" :placeholder="t('sessions.searchPlaceholder')" data-test="history-search" @keydown.escape="search = ''" />
        </div>
        <div class="kt-v2-edge flex rounded-lg border overflow-hidden text-xs" role="radiogroup" :aria-label="t('sessions.sortBy')">
          <button v-for="o in SORTS" :key="o.value" type="button" role="radio" :aria-checked="sort === o.value" class="h-8 px-3" :class="sort === o.value ? 'bg-iolite text-white' : 'text-warm-600 dark:text-warm-300 hover:bg-warm-100 dark:hover:bg-warm-800'" :data-test="`history-sort-${o.value}`" @click="sort = o.value">{{ t(o.label) }}</button>
        </div>
        <el-select v-model="project" :placeholder="t('lab.history.allProjects')" size="small" class="history-project !w-44" :aria-label="t('lab.history.project')" data-test="history-project">
          <el-option value="" :label="t('lab.history.allProjects')" />
          <el-option v-for="p in projectOptions" :key="p.id" :value="p.id" :label="p.name" />
          <el-option :value="NO_PROJECT" :label="t('lab.history.noProject')" />
        </el-select>
        <button type="button" :class="[GHOST, grouped ? '!border-iolite text-iolite' : '']" :aria-pressed="grouped" data-test="history-group" @click="grouped = !grouped">
          <span class="i-carbon-folders" /><span class="history-word">{{ t("lab.history.groupByProject") }}</span>
        </button>
        <button v-if="isCompact" type="button" :class="GHOST" :disabled="loading" :title="t('lab.history.refresh')" data-test="history-refresh" @click="fetchSessions(true)"><span class="i-carbon-renew" :class="loading ? 'animate-spin' : ''" /></button>
      </div>

      <div v-if="error" class="kt-v2-card p-6 text-center flex flex-col items-center gap-2" role="alert">
        <span class="text-sm text-warm-700 dark:text-warm-200">{{ t("sessions.failedTitle") }}</span>
        <span class="text-xs text-warm-500">{{ error }}</span>
        <button type="button" :class="GHOST" @click="fetchSessions(true)"><span class="i-carbon-renew" />{{ t("common.retry") }}</button>
      </div>
      <div v-else-if="loading && !rows.length" class="kt-v2-card p-8 text-center text-sm text-warm-500">{{ t("sessions.loading") }}</div>
      <div v-else-if="!rows.length" class="kt-v2-card p-8 text-center flex flex-col gap-1" data-test="history-empty">
        <span class="text-sm text-warm-600 dark:text-warm-300">{{ filtered ? t("sessions.noMatch", { query: search }) : project ? t("lab.history.projectEmpty") : t("sessions.noSaved") }}</span>
        <span v-if="!filtered && !project" class="text-xs text-warm-500">{{ t("sessions.noSavedHint") }}</span>
      </div>

      <ul v-else class="history-list kt-v2-card !p-0 overflow-hidden" :class="loading ? 'opacity-60' : ''">
        <template v-for="{ key: entryKey, head, row: r } in entries" :key="entryKey">
          <li v-if="head" class="kt-v2-line border-b flex items-center gap-2 px-4 py-1.5 bg-warm-100/60 dark:bg-warm-800/40 text-[11px] uppercase tracking-wider text-warm-600 dark:text-warm-300" :data-test="`history-group-${head.id || NO_PROJECT}`">
            <span :class="head.id ? 'i-carbon-folder' : 'i-carbon-document-blank'" class="shrink-0" />
            <span class="truncate font-medium">{{ head.id ? head.name || head.id : t("lab.history.noProject") }}</span>
            <span class="font-mono text-warm-500">{{ head.rows.length }}</span>
          </li>
          <li v-else class="kt-v2-line border-b last:border-b-0 history-row grid items-center gap-x-3 px-4 py-2.5 hover:bg-warm-100/60 dark:hover:bg-warm-800/40" :data-test="`history-row-${r.key}`">
            <button type="button" class="w-5 h-5 flex items-center justify-center rounded text-warm-500 hover:text-iolite hover:bg-iolite/10" :aria-expanded="expanded.has(r.key)" :title="expanded.has(r.key) ? t('lab.history.hideQuote') : t('lab.history.showQuote')" data-test="history-expand" @click="toggle(r.key)">
              <span :class="expanded.has(r.key) ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" />
            </button>
            <div class="min-w-0">
              <div class="history-head flex items-center gap-x-2 gap-y-0.5 min-w-0">
                <span class="history-label text-[13px] font-medium text-warm-800 dark:text-warm-100" :title="r.label" data-test="history-label">{{ r.label }}</span>
                <span v-if="r.status" class="shrink-0 text-[10px] px-1.5 rounded flex items-center gap-1" :class="STATUS_CHIP[r.status]" :title="r.status === 'running' ? '' : t(`lab.history.status.${r.status}Hint`)" :data-test="`history-status-${r.status}`"><span class="w-1.5 h-1.5 rounded-full bg-current" />{{ t(`lab.history.status.${r.status}`) }}</span>
                <span v-if="r.gemId" class="shrink-0 text-[10px] px-1.5 rounded bg-iolite/10 text-iolite dark:text-iolite-light" data-test="history-gem">Gem</span>
                <span v-if="r.startedBy" class="shrink-0 max-w-40 truncate text-[10px] px-1.5 rounded bg-taaffeite/10 text-taaffeite dark:text-taaffeite-light" data-test="history-started-by">{{ t("symbionts.startedBy", { name: r.startedBy }) }}</span>
                <span v-if="r.labelFrom !== 'recipe' && r.recipe" class="history-recipe kt-v2-edge max-w-40 truncate text-[10px] px-1.5 rounded border font-mono text-warm-500" :title="r.recipe">{{ r.recipe }}</span>
                <KeptFromChip v-if="r.keptFrom" :machine="r.keptFrom" />
                <span v-else-if="r.forkedFrom" class="shrink-0 text-[10px] px-1.5 rounded bg-iolite/10 text-iolite dark:text-iolite-light" :title="r.forkedFrom">{{ t("lab.history.fork") }}</span>
                <span v-if="r.forks" class="shrink-0 text-[10px] px-1.5 rounded bg-aquamarine/10 text-aquamarine-shadow dark:text-aquamarine-light">{{ t("lab.history.forks", { n: r.forks }) }}</span>
                <span v-if="r.migratedFrom" class="shrink-0 text-[10px] px-1.5 rounded bg-amber/10 text-amber-shadow dark:text-amber-light">{{ t("lab.history.migrated", { v: r.migratedFrom }) }}</span>
              </div>
              <div v-if="r.line" class="text-[12px] text-warm-600 dark:text-warm-300 truncate" :title="r.line" data-test="history-line">
                {{ r.line }}<span v-if="r.line === r.summary && r.summaryFrom" class="text-[11px] text-warm-400"> · {{ t(`lab.history.summary.${r.summaryFrom}`) }}</span>
              </div>
              <div class="flex items-center gap-1.5 min-w-0 text-[11px] text-warm-500">
                <span v-if="r.config" class="font-mono shrink-0">{{ r.config }}</span>
                <span v-if="r.agents" class="shrink-0">{{ r.config ? "· " : "" }}{{ t("sessions.agentCount", { count: r.agents }) }}</span>
                <span v-if="r.turns" class="shrink-0">{{ r.config || r.agents ? "· " : "" }}{{ t("lab.history.turns", { n: r.turns }) }}</span>
                <button v-if="r.projectName" type="button" class="kt-tap-around kt-v2-edge min-w-0 max-w-48 flex items-center gap-1 px-1.5 rounded border hover:border-iolite/50 hover:text-iolite" :title="r.pwd || r.projectName" data-test="history-project-chip" @click="project = r.projectId">
                  <span class="i-carbon-folder shrink-0" /><span class="truncate">{{ r.projectName }}</span>
                </button>
                <span v-else-if="r.pwdName" class="font-mono truncate" :title="r.pwd">{{ r.config || r.agents || r.turns ? "· " : "" }}{{ r.pwdName }}</span>
              </div>
              <p v-if="takeoverOf(r)" class="m-0 mt-1 text-xs text-warm-500 dark:text-warm-400" data-test="history-takeover">{{ takeoverOf(r) }}</p>
            </div>
            <span class="history-when text-[11px] text-warm-500 tabular-nums" data-test="history-when" :title="r.lastActive">{{ whenLabel(r.lastActive, t) }}</span>
            <div class="history-actions flex items-center gap-1.5">
              <button type="button" :class="GHOST" data-test="history-view" @click="view(r)">
                <span class="i-carbon-view" /><span class="history-word">{{ t("common.view") }}</span>
              </button>
              <button type="button" class="h-8 px-3 rounded-lg text-xs bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50 flex items-center justify-center gap-1.5" :disabled="!!resuming" data-test="history-resume" @click="resume(r)"><span :class="resuming === r.key ? 'i-carbon-renew animate-spin' : r.live ? 'i-carbon-chat' : 'i-carbon-play'" />{{ resuming === r.key ? resumeLabel(t, resuming) : t(r.live ? "common.open" : "common.resume") }}</button>
              <el-dropdown trigger="click" @command="(cmd) => onMore(cmd, r)">
                <button type="button" :class="GHOST" :title="t('common.more')" data-test="history-more"><span class="i-carbon-overflow-menu-horizontal" /></button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item command="resumeInspector" :disabled="!!resuming"><span class="i-carbon-radar mr-1" />{{ t(r.live ? "lab.history.openInspector" : "lab.history.resumeInspector") }}</el-dropdown-item>
                    <el-dropdown-item divided command="rename"><span class="i-carbon-edit mr-1" />{{ t("lab.history.rename") }}</el-dropdown-item>
                    <el-dropdown-item command="editSummary"><span class="i-carbon-text-short-paragraph mr-1" />{{ t("lab.history.editSummary") }}</el-dropdown-item>
                    <el-dropdown-item command="regenerate"><span class="i-carbon-magic-wand mr-1" />{{ t("lab.history.regenerate") }}</el-dropdown-item>
                    <el-dropdown-item command="buildEmbeddings" :disabled="r.hasVectorIndex"><span class="i-carbon-machine-learning-model mr-1" />{{ t("sessions.buildEmbeddings") }}</el-dropdown-item>
                    <el-dropdown-item command="rebuildEmbeddings" :disabled="!r.hasVectorIndex"><span class="i-carbon-renew mr-1" />{{ t("sessions.rebuildEmbeddings") }}</el-dropdown-item>
                    <el-dropdown-item divided command="delete"><span class="i-carbon-trash-can mr-1 text-coral" />{{ t("common.delete") }}</el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
            <div v-if="expanded.has(r.key)" class="history-detail mt-2 mb-1 flex flex-col gap-2" data-test="history-detail">
              <HistoryQuote :session-key="r.key" :reload-key="r.lastActive" />
            </div>
          </li>
        </template>
      </ul>

      <footer v-if="total > PAGE" class="flex items-center justify-end gap-2 text-xs text-warm-500">
        <span>{{ offset + 1 }}–{{ Math.min(offset + PAGE, total) }} / {{ total }}</span>
        <button type="button" :class="GHOST" :disabled="loading || offset === 0" data-test="history-prev" @click="page(-1)"><span class="i-carbon-chevron-left" />{{ t("sessions.prev") }}</button>
        <button type="button" :class="GHOST" :disabled="loading || offset + PAGE >= total" data-test="history-next" @click="page(1)">{{ t("sessions.next") }}<span class="i-carbon-chevron-right" /></button>
      </footer>
    </div>
    <BuildEmbeddingsModal v-if="buildTarget" v-model="buildOpen" :session-name="buildTarget.key" :rebuild="buildRebuild" @completed="fetchSessions(true)" />
  </div>
</template>

<script setup>
import { resumeLabel } from "@/utils/resumeProgress"
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import BuildEmbeddingsModal from "@/components/sessions/modals/BuildEmbeddingsModal.vue"
import { useMachineTexts } from "@/components/cluster/away/useMachineTexts"
import HistoryQuote from "@/components/shell/history/HistoryQuote.vue"
import KeptFromChip from "@/components/shell/history/KeptFromChip.vue"
import { groupByProject, historyRow, resumeNode, whenLabel } from "@/components/shell/history/historyRows"
import { editSummary, regenerateSummary, renameSession } from "@/components/shell/history/sessionLabelActions"
import { useDensity } from "@/composables/useDensity"
import { useClusterStore } from "@/stores/cluster"
import { useConversationsStore } from "@/stores/conversations"
import { useInstancesStore } from "@/stores/instances"
import { NO_PROJECT, useProjectsStore } from "@/stores/projects"
import { useTabsStore } from "@/stores/tabs"
import { sessionAPI } from "@/utils/api"
import { useI18n } from "@/utils/i18n"

/**
 * Every saved session: search, sort, then view its
 * history or resume it (on the machine it last ran on unless another is
 * picked), or open it when it runs already. Each row shows the name, status, one-line summary and shape; its
 * chevron quotes the latest exchanges. Also renames, edits or regenerates the
 * summary, builds search indexes and deletes. A project filter and a
 * grouping by project live on the tab, so the sidebar's "Show all" lands
 * filtered and a reload keeps both.
 */
const props = defineProps({ tab: { type: Object, default: null } })
const PAGE = 30
const GHOST = "kt-v2-edge kt-v2-panel h-8 px-2.5 rounded-lg border text-xs text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center justify-center gap-1.5 disabled:opacity-50"
const STATUS_CHIP = {
  running: "bg-aquamarine/10 text-aquamarine-shadow dark:text-aquamarine-light",
  crashed: "bg-coral/10 text-coral",
  shutdown: "bg-amber/10 text-amber-shadow dark:text-amber-light",
  away: "bg-warm-500/10 text-warm-600 dark:text-warm-300",
}
const SORTS = [
  { value: "last_active", label: "lab.history.recent" },
  { value: "created_at", label: "lab.history.created" },
]

const { t } = useI18n()
const { awaySentence, onReturn } = useMachineTexts()
const { isCompact } = useDensity()
const tabs = useTabsStore()
const instances = useInstancesStore()
const conversations = useConversationsStore()
const cluster = useClusterStore()
const projects = useProjectsStore()

const sessions = ref([])
const total = ref(0)
const offset = ref(0)
const loading = ref(false)
const error = ref("")
const search = ref("")
const sort = ref("last_active")
const resumeOn = ref("")
const project = ref(props.tab?.project || "")
const grouped = ref(Boolean(props.tab?.groupByProject))
const resuming = ref("")
const buildTarget = ref(null)
const buildOpen = ref(false)
const buildRebuild = ref(false)
const expanded = ref(new Set())
let generation = 0
let searchTimer = null

const rows = computed(() => sessions.value.map((s) => ({ ...historyRow(s), live: conversations.liveBySavedName.get(s.name) || null })))
const filtered = computed(() => !!search.value.trim())
const entries = computed(() => {
  if (!grouped.value) return rows.value.map((row) => ({ key: row.key, row }))
  return groupByProject(rows.value).flatMap((head) => [{ key: `head:${head.id}`, head }, ...head.rows.map((row) => ({ key: row.key, row }))])
})
const projectOptions = computed(() => {
  const list = projects.projects.map((p) => ({ id: p.id, name: p.name || p.path }))
  const current = project.value
  if (current && current !== NO_PROJECT && !list.some((p) => p.id === current)) {
    const named = rows.value.find((r) => r.projectId === current)
    list.push({ id: current, name: named?.projectName || current })
  }
  return list
})
const byKey = computed(() => new Map(sessions.value.map((s) => [s.name, s])))

/** What resuming this row on the picked machine means while its own is away, or "". */
function takeoverOf(r) {
  const machine = cluster.awayOf(r.key, r.status === "away" ? r.node : "")
  if (!machine || !resumeOn.value || resumeOn.value === machine.nodeId) return ""
  return `${awaySentence(machine)} ${onReturn(machine)}`
}

async function fetchSessions(refresh = false) {
  const mine = ++generation
  clearTimeout(searchTimer)
  loading.value = true
  error.value = ""
  try {
    const filter = project.value ? { project: project.value } : {}
    const data = await sessionAPI.list({ limit: PAGE, offset: offset.value, search: search.value.trim(), refresh, sort: sort.value, ...filter })
    if (mine !== generation) return
    sessions.value = data?.sessions || []
    total.value = data?.total || 0
    // A session that came back with its machine can be running before the open list knows.
    if (rows.value.some((row) => row.status === "running" && !row.live)) conversations.fetchAll()
  } catch (err) {
    if (mine === generation) error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    if (mine === generation) loading.value = false
  }
}

// Typing waits for a pause; a sort change reloads at once. Either way older replies are dropped.
watch(search, () => {
  generation++
  clearTimeout(searchTimer)
  offset.value = 0
  loading.value = true
  searchTimer = setTimeout(() => fetchSessions(), 300)
})
watch(sort, () => {
  offset.value = 0
  fetchSessions()
})
watch(project, (value) => {
  offset.value = 0
  if (props.tab?.id) tabs.setHistoryView(props.tab.id, { project: value })
  fetchSessions()
})
watch(
  () => cluster.awayKey,
  () => fetchSessions(true),
)
watch(grouped, (value) => {
  if (props.tab?.id) tabs.setHistoryView(props.tab.id, { groupByProject: value })
})
watch(
  () => props.tab?.projectRequest,
  () => {
    if (typeof props.tab?.project === "string") project.value = props.tab.project
  },
)

function page(delta) {
  offset.value = Math.max(0, offset.value + delta * PAGE)
  fetchSessions()
}

function view(r) {
  tabs.openTab({ kind: "session-viewer", id: `session:${r.key}`, name: r.key, config_name: r.label })
}

async function resume(r, attachMode = "chat") {
  if (resuming.value) return
  resuming.value = r.key
  try {
    if (r.live) {
      await conversations.openSurface(r.live, "chat")
      if (attachMode === "both") await conversations.openSurface(r.live, "inspector")
      return
    }
    const id = await tabs.createSession({ kind: "resume", sessionName: r.key, attachMode, onNode: resumeNode(byKey.value.get(r.key), resumeOn.value) })
    if (id) {
      await instances.fetchAll()
      ElMessage.success(t("sessions.resumed", { name: r.label }))
    }
  } catch (err) {
    ElMessage.error(t("sessions.resumeFailed", { message: err?.response?.data?.detail || err?.message || String(err) }))
  } finally {
    resuming.value = ""
  }
}

async function remove(r) {
  try {
    await ElMessageBox.confirm(t("sessions.deleteConfirm", { name: r.key }), t("common.delete"), { type: "warning", confirmButtonText: t("common.delete"), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  try {
    await sessionAPI.delete(r.key)
    ElMessage.success(t("sessions.deleted"))
    await fetchSessions(true)
  } catch (err) {
    ElMessage.error(t("sessions.deleteFailed", { message: err?.response?.data?.detail || err?.message || String(err) }))
  }
}

function toggle(key) {
  const next = new Set(expanded.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expanded.value = next
}

async function relabel(action) {
  if (await action) await fetchSessions(true)
}

function onMore(cmd, r) {
  if (cmd === "resumeInspector") resume(r, "both")
  else if (cmd === "delete") remove(r)
  else if (cmd === "rename") relabel(renameSession(t, r.key, r.labelFrom === "title" ? r.label : ""))
  else if (cmd === "editSummary") relabel(editSummary(t, r.key, r.summaryText))
  else if (cmd === "regenerate") relabel(regenerateSummary(t, r.key))
  else {
    buildTarget.value = r
    buildRebuild.value = cmd === "rebuildEmbeddings"
    buildOpen.value = true
  }
}

onMounted(() => {
  fetchSessions()
  if (!projects.loaded) void projects.load()
})
onBeforeUnmount(() => {
  generation++
  clearTimeout(searchTimer)
})
</script>

<style scoped>
/* A row follows the list's own width, not the window's: the rail beside it takes a share on a tablet. */
.history-page,
.history-list {
  container-type: inline-size;
}
.history-row {
  grid-template-columns: 20px minmax(0, 1fr) auto;
}
.history-row > :first-child {
  align-self: start;
}
.history-head {
  flex-wrap: wrap;
}
.history-label {
  flex: 1 0 100%;
  display: -webkit-box;
  overflow: hidden;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.history-row > :nth-child(2),
.history-detail {
  grid-column: 2 / -1;
}
.history-when {
  grid-column: 2;
}
.history-when,
.history-actions {
  margin-top: 0.375rem;
}
@container (max-width: 27rem) {
  .history-word {
    display: none;
  }
}
@container (max-width: 20rem) {
  .history-project {
    flex: 1 1 6rem;
    width: 6rem !important;
  }
  .history-when,
  .history-actions {
    grid-column: 2 / -1;
    justify-self: start;
  }
}
@container (min-width: 46rem) {
  .history-row {
    grid-template-columns: 20px minmax(0, 1fr) 88px auto;
  }
  .history-row > :first-child {
    align-self: center;
  }
  .history-row > :nth-child(2) {
    grid-column: 2;
  }
  .history-head {
    flex-wrap: nowrap;
  }
  .history-label {
    flex: 0 1 auto;
    display: block;
    min-width: 0;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .history-recipe {
    min-width: 0;
    flex-shrink: 4;
  }
  .history-when {
    grid-column: 3;
    text-align: right;
  }
  .history-when,
  .history-actions {
    margin-top: 0;
  }
}
</style>
