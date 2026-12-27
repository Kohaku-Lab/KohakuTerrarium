<template>
  <div v-if="isCompact" class="kt-v2-canvas h-full flex flex-col min-h-0" data-test="v2-debug-tab">
    <TouchPage v-if="selectedRow && view !== 'prompt'" :title="selectedRow.kind" :scroll="false" test-id="v2-debug-detail" @back="selectedKey = null">
      <EventDetail :row="selectedRow" class="flex-1 min-h-0" />
    </TouchPage>
    <template v-else>
      <div class="kt-v2-line shrink-0 flex flex-col gap-2 px-3 py-2 border-b">
        <nav class="flex gap-1 overflow-x-auto scrollbar-none" :aria-label="t('tab.debug')" role="tablist" @wheel="wheelAlong">
          <button v-for="v in views" :key="v.id" role="tab" :aria-selected="view === v.id" class="h-9 px-3 shrink-0 rounded-lg kt-text-body flex items-center gap-1.5" :class="view === v.id ? 'bg-iolite/12 text-iolite dark:text-iolite-light font-medium' : 'text-warm-600 dark:text-warm-300 active:bg-warm-200/60 dark:active:bg-warm-800'" :data-test="`v2-debug-view-${v.id}`" @click="setView(v.id)"><span :class="v.icon" />{{ t(`debug.${v.id}`) }}</button>
        </nav>
        <div class="flex items-center gap-1">
          <template v-if="view !== 'prompt'">
            <el-input v-model="query" class="flex-1 min-w-0" clearable :placeholder="t('debug.filter')" data-test="v2-debug-filter" />
            <el-select v-model="kind" :aria-label="t('debug.allKinds')" class="!w-28 shrink-0" :placeholder="t('debug.allKinds')" clearable>
              <el-option v-for="k in kinds" :key="k" :label="k" :value="k" />
            </el-select>
            <button class="w-10 h-10 shrink-0 rounded-lg flex items-center justify-center" :class="paused ? 'bg-amber/15 text-amber-shadow dark:text-amber-light' : 'text-warm-500'" :aria-label="paused ? t('debug.resume') : t('debug.pause')" data-test="v2-debug-pause" @click="togglePause"><span :class="paused ? 'i-carbon-play' : 'i-carbon-pause'" /></button>
          </template>
          <span v-else class="flex-1 min-w-0 truncate kt-text-caption text-warm-500">{{ promptTarget }}</span>
          <button class="w-10 h-10 shrink-0 rounded-lg flex items-center justify-center text-warm-500" :aria-label="t('debug.download')" data-test="v2-debug-download" @click="download"><span class="i-carbon-download" /></button>
        </div>
        <div v-if="view !== 'prompt'" class="flex items-center gap-2 kt-text-caption text-warm-400">
          <span class="font-mono">{{ t("debug.count", { shown: filtered.length, total: sourceRows.length }) }}</span>
          <span v-if="view === 'logs'" class="flex items-center gap-1"><span class="w-1.5 h-1.5 rounded-full" :class="logs.connected.value ? 'bg-aquamarine' : 'bg-warm-400'" />{{ logs.connected.value ? t("debug.connected") : t("debug.connecting") }}</span>
          <el-select :aria-label="t('debug.allSources')" v-if="sources.length > 1" v-model="source" size="small" class="!w-32 shrink-0" :placeholder="t('debug.allSources')" clearable data-test="v2-debug-source">
            <el-option v-for="s in sources" :key="s" :label="t(`debug.source.${s}`)" :value="s" />
          </el-select>
          <button v-if="view === 'logs'" class="ml-auto h-8 px-2 rounded text-warm-500" @click="logs.clear()">{{ t("debug.clear") }}</button>
          <el-select v-if="view === 'trace' && beside.runs.value.length" v-model="beside.chosen.value" :aria-label="traceScope" class="min-w-0 flex-1" :placeholder="traceScope" clearable data-test="v2-debug-whose">
            <el-option v-for="run in beside.runs.value" :key="run.id" :label="run.label" :value="run.id" />
          </el-select>
          <span v-else-if="view === 'trace'" class="truncate">{{ traceScope }}</span>
        </div>
      </div>
      <div v-if="view === 'prompt'" class="flex-1 min-h-0">
        <div v-if="!promptTarget" class="h-full flex items-center justify-center kt-text-caption text-warm-400">{{ t("debug.promptUnavailable") }}</div>
        <EventDetail v-else mode="prompt" :prompt-text="promptFor === promptTarget ? promptText : ''" :previous-text="promptFor === promptTarget ? previousPrompt : ''" :prompt-target="promptTarget" :prompt-fetched-at="promptFetchedAt" :prompt-loading="promptLoading" :prompt-error="promptError" @refresh="loadPrompt" />
      </div>
      <div v-else class="kt-v2-panel flex-1 min-h-0">
        <EventList :rows="filtered" :selected-key="selectedKey" :tail="view === 'logs'" :empty-label="sourceRows.length ? t('debug.empty') : noneText" @select="selectedKey = $event" />
      </div>
    </template>
  </div>

  <div v-else ref="rootEl" class="kt-v2-canvas kt-pane h-full flex flex-col min-h-0" data-test="v2-debug-tab">
    <div class="kt-v2-line min-h-11 shrink-0 flex flex-wrap items-center gap-x-2 tight:gap-x-1 gap-y-1 py-1 px-4 tight:px-3 border-b">
      <nav class="shrink-0 max-w-full overflow-x-auto scrollbar-none flex items-center rounded-lg bg-warm-200/60 dark:bg-warm-800/70 p-0.5" :aria-label="t('tab.debug')" role="tablist" @wheel="wheelAlong">
        <button v-for="v in views" :key="v.id" role="tab" :aria-selected="view === v.id" class="shrink-0 h-7 px-3 tight:px-2 rounded-md kt-text-body flex items-center gap-1.5" :class="view === v.id ? 'bg-white dark:bg-warm-950 text-warm-800 dark:text-warm-100 shadow-sm' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :data-test="`v2-debug-view-${v.id}`" @click="setView(v.id)"><span class="tight:hidden" :class="v.icon" />{{ t(`debug.${v.id}`) }}</button>
      </nav>
      <span v-if="view !== 'prompt'" class="hidden tight:block basis-full -mt-1" />
      <template v-if="view !== 'prompt'">
        <el-input v-model="query" size="small" class="!w-84 tight:flex-1 min-w-24 tight:min-w-16" clearable :placeholder="t('debug.filter')" data-test="v2-debug-filter" />
        <el-select v-model="kind" :aria-label="t('debug.allKinds')" size="small" class="!w-36 tight:!w-24 shrink-0" :placeholder="t('debug.allKinds')" clearable>
          <el-option v-for="k in kinds" :key="k" :label="k" :value="k" />
        </el-select>
        <el-select v-if="sources.length > 1" v-model="source" :aria-label="t('debug.allSources')" size="small" class="!w-40 tight:!w-24 shrink-0" :placeholder="t('debug.allSources')" clearable data-test="v2-debug-source">
          <el-option v-for="s in sources" :key="s" :label="t(`debug.source.${s}`)" :value="s" />
        </el-select>
        <div class="shrink-0 flex items-center gap-2 tight:gap-1">
          <span class="shrink-0 whitespace-nowrap kt-text-caption font-mono text-warm-400">{{ t("debug.count", { shown: filtered.length, total: sourceRows.length }) }}</span>
          <span v-if="view === 'logs'" class="shrink-0 whitespace-nowrap flex items-center gap-1 kt-text-caption text-warm-400"> <span class="w-1.5 h-1.5 rounded-full" :class="logs.connected.value ? 'bg-aquamarine' : 'bg-warm-400'" />{{ logs.connected.value ? t("debug.connected") : t("debug.connecting") }} </span>
        </div>
        <el-select v-if="view === 'trace' && beside.runs.value.length" v-model="beside.chosen.value" :aria-label="traceScope" size="small" class="!w-84 tight:!w-48 min-w-0" :placeholder="traceScope" clearable data-test="v2-debug-whose">
          <el-option v-for="run in beside.runs.value" :key="run.id" :label="run.label" :value="run.id" />
        </el-select>
        <span v-else-if="view === 'trace'" class="kt-text-caption text-warm-500 truncate">{{ traceScope }}</span>
      </template>
      <div class="ml-auto shrink-0 flex items-center gap-2 tight:gap-1">
        <template v-if="view !== 'prompt'">
          <button class="shrink-0 whitespace-nowrap h-7 px-2 rounded-md kt-text-body flex items-center gap-1" :class="paused ? 'bg-amber/15 text-amber-shadow dark:text-amber-light' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" data-test="v2-debug-pause" :title="paused ? t('debug.resume') : t('debug.pause')" @click="togglePause">
            <span :class="paused ? 'i-carbon-play' : 'i-carbon-pause'" /><span class="tight:hidden">{{ paused ? t("debug.resume") : t("debug.pause") }}</span>
          </button>
          <button v-if="view === 'logs'" class="h-7 px-2 rounded-md kt-text-body text-warm-500 hover:text-warm-800 dark:hover:text-warm-200" @click="logs.clear()">{{ t("debug.clear") }}</button>
        </template>
        <button class="shrink-0 whitespace-nowrap h-7 px-2 rounded-md kt-text-body flex items-center gap-1 text-warm-500 hover:text-warm-800 dark:hover:text-warm-200" data-test="v2-debug-download" :title="t('debug.download')" @click="download">
          <span class="i-carbon-download" /><span class="tight:hidden">{{ t("debug.download") }}</span>
        </button>
        <button v-if="!inEditor()" class="shrink-0 whitespace-nowrap h-7 px-2 rounded-md kt-text-body flex items-center gap-1 text-warm-500 hover:text-warm-800 dark:hover:text-warm-200" data-test="v2-debug-record" :title="t('debug.recordAbout')" :aria-label="t('debug.recordAbout')" @click="openRecord">
          <span class="i-carbon-radar" /><span class="tight:hidden">{{ t("debug.record") }}</span>
        </button>
      </div>
    </div>

    <div v-if="view === 'prompt'" class="flex-1 min-h-0">
      <div v-if="!promptTarget" class="h-full flex items-center justify-center kt-text-caption text-warm-400">{{ t("debug.promptUnavailable") }}</div>
      <EventDetail v-else mode="prompt" :prompt-text="promptFor === promptTarget ? promptText : ''" :previous-text="promptFor === promptTarget ? previousPrompt : ''" :prompt-target="promptTarget" :prompt-fetched-at="promptFetchedAt" :prompt-loading="promptLoading" :prompt-error="promptError" @refresh="loadPrompt" />
    </div>
    <div v-else class="flex-1 min-h-0 flex">
      <div v-show="!narrow || !selectedRow" class="kt-v2-panel kt-v2-edge flex-1 min-w-0" :class="narrow ? '' : 'border-r'">
        <EventList :rows="filtered" :selected-key="selectedKey" :tail="view === 'logs'" :empty-label="sourceRows.length ? t('debug.empty') : noneText" @select="selectedKey = $event" />
      </div>
      <div v-if="!narrow || selectedRow" class="kt-v2-canvas flex flex-col min-h-0" :class="narrow ? 'flex-1 min-w-0' : 'w-[44%] min-w-80 shrink-0'">
        <button v-if="narrow" type="button" class="kt-v2-line shrink-0 h-9 px-3 flex items-center gap-1.5 border-0 border-b kt-text-body text-warm-600 dark:text-warm-300 hover:text-iolite" data-test="v2-debug-back" @click="selectedKey = null"><span class="i-carbon-arrow-left" />{{ t(`debug.${view}`) }}</button>
        <EventDetail :row="selectedRow" class="flex-1 min-h-0" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, shallowRef, watch } from "vue"

import { wheelAlong } from "@/design/dom/wheelAlong"
import { useNarrow } from "@/design/split/useNarrow"
import EventDetail from "@/features/session/debug/EventDetail.vue"
import EventList from "@/features/session/debug/EventList.vue"
import { eventRows, filterRows, logRows, rowKinds, rowPayload, rowSources, runRows, safeJson, traceRows } from "@/features/session/model/debug/debugModel"
import { tabLabel } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useBesideRuns } from "@/features/session/model/debug/useBesideRuns"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { focusedCreature } from "@/features/session/model/widgets/widgetData"
import TouchPage from "@/features/phone/TouchPage.vue"
import { useDensity } from "@/platform/device/useDensity"
import { inEditor } from "@/platform/desktop/vscode/editor"
import { useLogStream } from "@/platform/ws/useLogStream"
import { useAccessStore } from "@/platform/hosts/access"
import { useAuthStore } from "@/platform/hosts/auth"
import { terrariumAPI } from "@/platform/api/api"
import { CLOCK_SECONDS, dateText } from "@/platform/time/dateText"
import { useTabsStore } from "@/state/tabs/tabs"

/**
 * The v2 Debug tab: Events (every conversation's messages), Logs (the
 * log of the server and of its creatures), Prompt (the focused agent's system prompt) and
 * Trace (the focused conversation's tool calls), each a windowed list
 * beside a detail pane. Rows are built only for the view on screen. Phones and
 * narrow panes show the list full width and a row's detail in its place.
 */
const VIEWS = [
  { id: "events", icon: "i-carbon-event" },
  { id: "logs", icon: "i-carbon-catalog" },
  { id: "prompt", icon: "i-carbon-document" },
  { id: "trace", icon: "i-carbon-flow-connection" },
]

const ctx = useSessionV2()
const t = useV2T()
const chat = ctx.chat
const { isCompact } = useDensity()
const rootEl = ref(null)
const narrow = useNarrow(rootEl, 40)
const logs = useLogStream({ autoConnect: false })

const access = useAccessStore()
const auth = useAuthStore()
const views = computed(() => VIEWS.filter((v) => access.isOpen(v.id)))
const view = computed(() => (access.isOpen(ctx.debugView.value) ? ctx.debugView.value : "events"))
/** Only administrators see the lines of the server; others would wait for them in vain. */
const noneText = computed(() => {
  if (view.value === "trace" && beside.chosen.value) return beside.error.value || t("loading")
  return t(`debug.none.${view.value === "logs" && !auth.mayChangeHost ? "logsOwn" : view.value}`)
})
const query = ref("")
const kind = ref("")
const source = ref("")
const selectedKey = ref(null)
const paused = ref(false)
const frozen = shallowRef(null)

const active = computed(() => ctx.tab.value === "debug")
const traceScope = computed(() => t("debug.traceScope", { name: chat.activeTab ? tabLabel(chat.activeTab, chat._rootSourceName) : "—" }))
const beside = useBesideRuns(ctx.sessionId, () => active.value && view.value === "trace")

// The log socket is open only while the Logs view is on screen.
watch(
  () => active.value && view.value === "logs",
  (on) => (on ? logs.connect() : logs.disconnect()),
  { immediate: true },
)

const liveRows = computed(() => {
  if (!active.value) return []
  if (view.value === "events") return eventRows(chat.messagesByTab, chat._rootSourceName)
  if (view.value === "logs") return logRows(logs.lines.value)
  if (view.value === "trace" && beside.chosen.value) return runRows(beside.events.value)
  if (view.value === "trace") return traceRows(chat.messagesByTab?.[chat.activeTab] || [])
  return []
})
const sourceRows = computed(() => frozen.value || liveRows.value)
const filtered = computed(() => filterRows(sourceRows.value, { query: query.value, kind: kind.value, source: source.value }))
const kinds = computed(() => rowKinds(sourceRows.value))
const sources = computed(() => (view.value === "logs" ? rowSources(sourceRows.value) : []))
const selectedRow = computed(() => (selectedKey.value ? sourceRows.value.find((r) => r.key === selectedKey.value) || null : null))

function setView(id) {
  ctx.debugView.value = id
}
watch(
  [view, beside.chosen],
  () => {
    kind.value = ""
    source.value = ""
    selectedKey.value = null
    paused.value = false
    frozen.value = null
  },
  { flush: "sync" },
)

function togglePause() {
  paused.value = !paused.value
  frozen.value = paused.value ? liveRows.value.slice() : null
}

// ── Prompt ──
const promptText = ref("")
const previousPrompt = ref("")
const promptLoading = ref(false)
const promptError = ref("")
const promptFetchedAt = ref("")
// The creature whose prompt `promptText` holds; the pane shows it only while it is still the target.
const promptFor = ref("")
const promptTarget = computed(() => focusedCreature(ctx.instance.value, chat.activeTab, chat._rootSourceName) || "")
let promptSeq = 0

async function loadPrompt() {
  const target = promptTarget.value
  const sid = ctx.sessionId.value
  if (!target || !sid) return
  const mine = ++promptSeq
  promptLoading.value = true
  promptError.value = ""
  try {
    const data = await terrariumAPI.getSystemPrompt(sid, target)
    if (mine !== promptSeq) return
    previousPrompt.value = promptFor.value === target ? promptText.value : ""
    promptText.value = data?.text || ""
    promptFor.value = target
    promptFetchedAt.value = dateText(new Date(), CLOCK_SECONDS)
  } catch (err) {
    if (mine === promptSeq) promptError.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    if (mine === promptSeq) promptLoading.value = false
  }
}

watch(
  () => [view.value === "prompt" && active.value, promptTarget.value],
  ([shown, target], previous) => {
    // A target change invalidates any fetch still in flight for the old one.
    if (previous && previous[1] !== target) {
      promptSeq += 1
      promptLoading.value = false
    }
    if (shown && target && promptFor.value !== target) loadPrompt()
  },
  { immediate: true },
)

// Room for two pages side by side, in px.
const TWO_PAGES = 800
const tabs = useTabsStore()
/** The inspector of this session, beside it where there is room. */
function openRecord() {
  const target = ctx.sessionId.value
  if (rootEl.value.clientWidth >= TWO_PAGES || tabs.groupCount > 1) tabs.openInspectorBeside(target)
  else tabs.openSurface(target, "inspector")
}

function download() {
  const stamp = new Date().toISOString().replace(/[:.]/g, "-")
  const isPrompt = view.value === "prompt"
  const body = isPrompt ? (promptFor.value === promptTarget.value ? promptText.value : "") : safeJson(filtered.value.map(rowPayload))
  const blob = new Blob([body], { type: isPrompt ? "text/plain" : "application/json" })
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = `kt-${view.value}-${stamp}.${isPrompt ? "txt" : "json"}`
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
</script>
