<template>
  <div class="kt-pane h-full min-h-0 flex flex-col overflow-hidden">
    <!-- Header strip — full viewport width so the session name +
         metadata line up with the tabs and content below. -->
    <div class="px-4 flex items-center gap-3 shrink-0" :class="touch ? 'pt-2.5 pb-1' : 'py-3'">
      <LookPair v-if="touch" :creatures="detail.meta?.live_graph_manifest?.creatures || []" class="shrink-0" data-test="saved-faces" />
      <div class="min-w-0 flex-1">
        <h1 v-if="!touch" class="kt-text-h2 font-bold text-warm-800 dark:text-warm-200 truncate">{{ displayName }}</h1>
        <p class="text-secondary kt-text-caption" :class="touch ? 'm-0' : 'truncate'">
          <template v-if="detail.meta">
            {{ kind }}<template v-if="!touch"> · v{{ detail.meta.format_version || 1 }} · {{ sessionName }}</template>
            <template v-if="detail.meta.last_active">
              · <span :class="touch && 'inline-block'">{{ t("sessionViewer.overview.lastActive") }}: {{ formatDate(detail.meta.last_active) }}</span></template
            >
          </template>
          <template v-else>—</template>
        </p>
        <p v-if="away" class="m-0 mt-1 flex items-start gap-1.5 kt-text-body leading-5 text-warm-700 dark:text-warm-200" role="status" data-test="saved-away"><span class="i-carbon-cloud-offline shrink-0 mt-0.5 text-warm-500" />{{ awaySentence(away) }}</p>
        <p v-if="live && detail.behind && detail.metaStatus !== 'not-found'" class="m-0 mt-1 flex items-start gap-1.5 kt-text-body leading-5 text-warm-700 dark:text-warm-200" role="status" data-test="record-behind"><span class="i-carbon-renew shrink-0 mt-0.5 text-warm-500" />{{ t("sessionViewer.behind") }}</p>
        <p v-for="part in missing" :key="part.name" class="m-0 mt-1 flex items-start gap-1.5 kt-text-body leading-5 text-warm-700 dark:text-warm-200" role="status" data-test="missing-part"><span class="i-carbon-cloud-offline shrink-0 mt-0.5 text-warm-500" />{{ part.text }}</p>
      </div>
    </div>

    <div v-if="gone" class="flex-1 min-h-0 flex flex-col items-center justify-center gap-3 px-6 text-center kt-text-body text-warm-600 dark:text-warm-400" role="status" data-test="saved-gone">
      <span class="i-carbon-warning-alt kt-text-h1" />
      <p class="m-0">{{ t("sessionViewer.gone") }}</p>
      <button type="button" class="kt-tap-around text-iolite dark:text-iolite-light hover:underline" @click="openPlace(['history'])">{{ t("lab.history.title") }}</button>
    </div>
    <!-- Tab strip — full width so it underlines all tabs across the
         page edge to edge. -->
    <div v-if="!gone" class="px-4 shrink-0 border-b border-warm-200 dark:border-warm-700">
      <div class="flex gap-0 overflow-x-auto" :class="touch ? 'scrollbar-none' : ''" @wheel="wheelAlong">
        <button v-for="tab in tabs" :key="tab.id" :title="tab.label" :aria-label="tab.label" class="px-4 tight:px-2.5 py-2 kt-text-body whitespace-nowrap border-b-2 transition-colors flex items-center gap-2" :class="[touch ? 'min-h-11' : '', detail.activeTab === tab.id ? 'border-iolite text-iolite' : 'border-transparent text-warm-500 hover:text-warm-700 dark:hover:text-warm-300']" @click="detail.setTab(tab.id)">
          <div :class="tab.icon" class="kt-text-emphasis shrink-0" />
          <span :class="touch || detail.activeTab === tab.id ? '' : 'tight:hidden'">{{ tab.label }}</span>
        </button>
      </div>
    </div>

    <!-- Body: tree pane + tab content. No max-width — the tree pane
         is a fixed 260px column and the tab content takes the rest of
         the viewport. -->
    <div v-if="!gone" class="flex-1 min-h-0 overflow-hidden" :class="touch && detail.activeTab === 'conv' ? '' : 'px-4 pb-4 pt-3'">
      <div class="h-full min-h-0 grid grid-cols-[260px_minmax(0,1fr)] lt-lg:grid-cols-1 narrow:grid-cols-1 gap-3">
        <!-- Tree pane (collapses on small screens) -->
        <div class="lt-lg:hidden narrow:hidden min-h-0 overflow-hidden">
          <SessionTreePane :display-name="detail.title || team || row.recipe || displayName" />
        </div>
        <!-- Tab content -->
        <div class="min-h-0 overflow-hidden">
          <SessionDetail />
        </div>
      </div>
    </div>
    <ResumeBar v-if="touch && !gone" :name="sessionName" :label="displayName" :meta="detail.meta" :parts="detail.parts" :line="detail.activeTab !== 'conv'" />
  </div>
</template>

<script setup>
import { computed, onUnmounted, provide, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { wheelAlong } from "@/design/dom/wheelAlong"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { useSessionMachine } from "@/features/cluster/away/useSessionMachine"
import { forgetSaved } from "@/features/history/list/deletion/forgetSaved"
import { historyRow } from "@/state/sessions/saved/historyRows"
import SessionDetail from "@/features/history/viewer/SessionDetail.vue"
import SessionTreePane from "@/features/history/viewer/SessionTreePane.vue"
import ResumeBar from "@/features/history/viewer/pages/ResumeBar.vue"
import LookPair from "@/features/looks/figure/LookPair.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { provideScope } from "@/platform/scope/useScope"
import { SAVED_SESSION_TITLE, useSavedSessionTitle } from "@/state/sessions/names/useSavedSessionTitle"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { drivesAPI } from "@/features/drives/store/drivesApi"
import { openPlace } from "@/features/places/places"
import { isSessionName } from "@/state/sessions/names/sessionName"
import { useTabsStore } from "@/state/tabs/tabs"
import { useDensity } from "@/platform/device/useDensity"
import { nameList } from "@/platform/i18n/nameList"
import { dateText } from "@/platform/time/dateText"
import { machineName } from "@/state/machines/machineName"
import { useI18n } from "@/platform/i18n/i18n"
import { driveKind } from "@/platform/ws/serverChanges/poller"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

const { t } = useI18n()
const props = defineProps({
  sessionNameProp: { type: String, required: true },
  // The inspector embeds this page for a LIVE session (addressed by its
  // graph_id): the Drives tab must read the live route, since the saved
  // sidecar read returns [] under the live writer lock. Saved viewers
  // leave this false and read the persisted sidecar (UXI-01 / item 17).
  live: { type: Boolean, default: false },
})

const sessionName = computed(() => props.sessionNameProp)

// The touch shell's header names the session; there, resuming is at the foot of the page.
const { isCompact } = useDensity()
const touch = computed(() => isCompact.value && !props.live)

// Scope the session-viewer stores (sessionDetail / eventStream /
// turnRollup) by session name. Two macro-shell session-viewer tabs
// then own independent meta / loaded events / tab selection, instead
// of trampling each other through a shared singleton.
provideScope(sessionName.value)

// Pass scope explicitly here — Vue 3's ``inject()`` doesn't see the
// caller's own ``provide()``, so this component itself must thread the
// scope in by hand to land on the same per-session store its
// descendants resolve. (Same-component caveat documented in
// ``useScope.js``.)
const detail = useSessionDetailStore(sessionName.value)
/** The session as History lists it. */
const row = computed(() => {
  const meta = detail.meta || {}
  return historyRow({ ...meta, name: "", title: detail.title, kt_name: meta.name, summary: detail.summaryLine, preview: detail.firstSaid, terrarium_name: meta.terrarium_name || meta.config_name })
})
const displayName = useSavedSessionTitle(
  () => sessionName.value,
  () => row.value.label,
  (title) => {
    if (detail.name === sessionName.value) detail.title = title
  },
)

provide(SAVED_SESSION_TITLE, displayName)
// Its tab has the name too when no list knows the session.
watch(
  () => (props.live || !detail.meta || detail.name !== sessionName.value ? "" : displayName.value),
  (name) => isSessionName(name, sessionName.value) && useTabsStore().renameSavedViewer(sessionName.value, name),
)

const { awaySentence } = useMachineTexts()
const { machine, savedRow } = useSessionMachine(
  () => sessionName.value,
  () => null,
  () => true,
)
/** The machine this session waits for, as the page of the open session names it. */
const away = computed(() => (props.live || machine.value?.silent || detail.parts.length ? null : machine.value))
/** Nothing is saved under this name. */
const gone = computed(() => !props.live && !away.value && detail.metaStatus === "not-found")
/** A session that comes back under this name, such as one opened from its file, is read again. */
watch(
  () => Boolean(savedRow.value),
  (listed) => listed && gone.value && detail.load(sessionName.value),
)
/** What another window did to it: its new name, or that it was deleted, which closes its tab. */
const openedWith = getRuntimeScope()
async function readAgain() {
  const name = sessionName.value
  const called = displayName.value
  if (props.live || away.value || openedWith !== getRuntimeScope() || detail.name !== name || !["success", "error"].includes(detail.metaStatus)) return
  await detail.loadMeta()
  if (sessionName.value !== name) return
  if (gone.value) {
    // A server that knows this login no more says the same.
    await useAuthStore().check()
    if (openedWith !== getRuntimeScope()) return
    await detail.loadMeta()
    if (sessionName.value !== name || !gone.value || openedWith !== getRuntimeScope()) return
    if (await forgetSaved([name])) ElMessage.info(t("sessions.deletedNamed", { name: called }))
  }
}
useServerChanged(["saved_sessions"], readAgain)
/** How many creatures the head of the page names. */
const SHOWN = 3
/** What is not there of a team on several machines. */
const missing = computed(() =>
  detail.parts
    .filter((part) => part.state)
    .map(({ name, node_id: node, agents, state }) => {
      const machine = machineName(node, t)
      return { name, text: t(state === "gone" ? "machine.partGone" : "machine.partAway", { machine, names: nameList(agents.map(detail.labelOf), SHOWN) }) }
    }),
)

/** The creatures of a team on several machines, "" for any other session. */
const team = computed(() =>
  detail.parts.length > 1
    ? nameList(
        detail.parts.flatMap((part) => part.agents.map(detail.labelOf)),
        SHOWN,
      )
    : "",
)

/** What the session is, with the name of its creature or team when the heading is another one. */
const kind = computed(() => {
  const word = t(team.value || detail.meta?.config_type === "terrarium" ? "common.terrarium" : "common.agent")
  const recipe = team.value || row.value.recipe
  return recipe && recipe !== displayName.value ? `${word} ${recipe}` : word
})

// Only surface the Drives tab when the session actually recorded Drives —
// a session with none must look byte-identical to today (no new chrome).
const hasDrives = ref(false)

const tabs = computed(() => {
  const base = [
    { id: "overview", label: t("sessionViewer.tabs.overview"), icon: "i-carbon-dashboard" },
    { id: "trace", label: t("sessionViewer.tabs.trace"), icon: "i-carbon-chart-line" },
    { id: "conv", label: t("sessionViewer.tabs.conv"), icon: "i-carbon-chat" },
    { id: "cost", label: t("sessionViewer.tabs.cost"), icon: "i-carbon-currency-dollar" },
    { id: "find", label: t("sessionViewer.tabs.find"), icon: "i-carbon-search" },
    { id: "diff", label: t("sessionViewer.tabs.diff"), icon: "i-carbon-compare" },
  ]
  if (hasDrives.value) base.push({ id: "drives", label: t("drive.title"), icon: "i-carbon-flow" })
  return base
})

const openTabs = useTabsStore()
/** What the page was opened to look for in the session; the search tab takes it. */
const lookFor = computed(() => (props.live ? "" : openTabs.byId[`session:${sessionName.value}`]?.search || ""))
watch(lookFor, (words) => words && detail.setTab("find"))

// Bumped on every probe so a slow response for a previously-selected
// session cannot commit to the shared ``hasDrives`` after the user has
// switched tabs (mirrors the chat store's request-generation idiom).
let probeGeneration = 0

async function probeDrives(name, again = false) {
  const generation = ++probeGeneration
  if (!again) hasDrives.value = false
  if (!name) return
  try {
    // A live session (inspector) reads the live route — its saved sidecar
    // read returns [] under the writer lock; a saved viewer reads the
    // persisted sidecar (UXI-01 / item 17).
    const data = props.live ? await drivesAPI.list(name) : await drivesAPI.savedList(name)
    if (generation !== probeGeneration) return
    const items = Array.isArray(data) ? data : data.drives || data.items || []
    hasDrives.value = items.length > 0
  } catch {
    // No persisted Drives (or session file missing) — the tab stays hidden.
    if (generation !== probeGeneration || again) return
    hasDrives.value = false
  }
}
// The first one a running session gets brings the tab.
useServerChanged(
  () => [props.live && !hasDrives.value ? driveKind(sessionName.value) : ""],
  () => probeDrives(sessionName.value, true),
)

function formatDate(iso) {
  if (!iso) return ""
  try {
    return dateText(new Date(iso))
  } catch {
    return iso
  }
}

watch(
  () => [sessionName.value, props.live],
  ([name, live]) => {
    if (!name) return
    detail.live = live
    // On a touch screen a session opens at what was said.
    const first = touch.value && !detail.name ? "conv" : detail.activeTab
    const tab = lookFor.value ? "find" : first
    detail.load(name, { tab })
    probeDrives(name)
  },
  { immediate: true },
)
</script>
