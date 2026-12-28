<template>
  <div ref="labEl" class="kt-tap kt-v2 kt-v2-canvas h-full flex flex-col overflow-hidden" data-test="lab">
    <header class="kt-v2-line kt-pane shrink-0 h-[52px] flex items-center gap-3 px-5 border-b">
      <h1 class="shrink-0 whitespace-nowrap kt-text-emphasis font-semibold text-warm-800 dark:text-warm-100">{{ t("lab.title") }}</h1>
      <div class="tight:hidden min-w-0 overflow-hidden whitespace-nowrap flex items-center gap-3 kt-text-caption text-warm-500" data-test="lab-counts">
        <span v-if="busy" data-test="lab-count-busy"
          ><span class="font-mono text-aquamarine-shadow dark:text-aquamarine-light">{{ busy }}</span> {{ t("lab.count.workingWord") }}</span
        >
        <span v-else-if="!loading && !sessions.length">{{ t("lab.nothingRunning") }}</span>
      </div>
      <span class="flex-1" />
      <button v-if="sessions.length && view !== 'graph'" type="button" class="shrink-0 whitespace-nowrap h-8 px-2.5 rounded-lg border kt-text-body flex items-center gap-1.5" :class="previews ? 'border-iolite/50 bg-iolite/10 text-iolite dark:text-iolite-light' : 'kt-v2-edge kt-v2-panel text-warm-700 dark:text-warm-200 hover:border-iolite/50'" :aria-pressed="previews" :title="t('lab.previews.hint')" data-test="lab-previews" @click="togglePreviews"><span class="i-carbon-thumbnail-preview" />{{ t("lab.previews") }}</button>
      <button type="button" class="shrink-0 whitespace-nowrap h-8 px-2.5 rounded-lg border kt-text-body flex items-center gap-1.5" :class="view === 'graph' ? 'border-iolite/50 bg-iolite/10 text-iolite dark:text-iolite-light' : 'kt-v2-edge kt-v2-panel text-warm-700 dark:text-warm-200 hover:border-iolite/50'" :aria-pressed="view === 'graph'" :title="t('lab.graphAll.hint')" data-test="lab-graph-all" @click="toggleGraph"><span class="i-carbon-network-3" />{{ t("lab.graphAll") }}</button>
      <button v-if="railCollapsed" type="button" class="shrink-0 whitespace-nowrap h-8 px-3 rounded-lg kt-text-body font-medium bg-iolite text-white hover:bg-iolite-shadow flex items-center gap-1.5" data-test="lab-new" @click="$emit('new', null)"><span class="i-carbon-add-large" />{{ t("lab.new.title") }}</button>
    </header>

    <div class="relative flex-1 min-h-0 flex">
      <section class="flex-1 min-w-0 min-h-0 flex flex-col gap-2.5 px-5 pt-3.5 pb-4 overflow-hidden" :class="{ 'kt-lab-under': covered }" data-test="lab-under">
        <LabRestoreBanner @restored="live.refresh()" />
        <NewerAppLine />
        <NewerPackagesLine />
        <InstallsLine />
        <LabOffers />
        <template v-if="sessions.length">
          <ConnectLine />
          <h2 class="shrink-0 flex items-center gap-1.5 kt-text-micro font-semibold text-warm-500">
            {{ t("lab.running") }}<span class="font-mono font-normal text-warm-400" data-test="lab-count-running">{{ sessions.length }}</span>
          </h2>
          <div ref="benchEl" class="flex-1 min-h-0 overflow-y-auto" data-test="lab-bench">
            <div class="grid content-start items-start" :style="{ gap: `${TILE.gap}px`, gridTemplateColumns: `repeat(auto-fill, minmax(min(100%, ${TILE.minWidth}px), 1fr))` }">
              <LabSessionTile v-for="(s, i) in sessions" :key="s.id" :session="s" :active="active.has(s.id)" :digest="digests[s.id] || null" :graph-height="previews ? heights[i] : 0" :scroller="benchEl" @focus="focusedId = $event" @open="actions.openChat" @menu="menu = $event" />
            </div>
            <LabAwayMachines v-if="cluster.away.length" class="mt-5" :rows="recent.rows.value" />
          </div>
        </template>
        <div v-else-if="!loading" class="flex-1 min-h-0 flex flex-col overflow-y-auto">
          <LabAwayMachines v-if="cluster.away.length" :rows="recent.rows.value" />
          <div class="flex-1 flex"><LabStart :starts="recent.starts.value" @new="$emit('new', $event)" /></div>
        </div>
        <LabCostLine class="shrink-0" />
      </section>
      <LabRecentPanel :recent="recent" :class="{ 'kt-lab-under': covered }" />

      <Transition name="kt-lab-zoom" @after-enter="covered = over">
        <LabFocus v-if="focused" :session="focused" :sessions="sessions" class="z-10" @back="focusedId = null" @focus="focusedId = $event" @open="actions.openChat" @inspector="actions.openInspector" />
        <div v-else-if="view === 'graph'" class="kt-v2-canvas absolute inset-0 z-10" data-test="lab-graph">
          <GraphSurface store-key="lab-graph" />
        </div>
      </Transition>
    </div>

    <GraphContextMenu v-if="menuSession" :x="menu.x" :y="menu.y" :flip-y="menu.flipY" :align="menu.align" :title="menuSession.name" :items="menuItems" @pick="onMenuPick" @close="menu = null" />
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"

import GraphContextMenu from "@/design/menu/GraphContextMenu.vue"
import { GraphSurface } from "@/features/graph/lazyGraphSurface"
import NewerPackagesLine from "@/features/catalog/newer/NewerPackagesLine.vue"
import NewerAppLine from "@/features/update/NewerAppLine.vue"
import LabRestoreBanner from "@/features/lab/LabRestoreBanner.vue"
import { LabCostLine } from "@/features/lab/cost/lazyCostLine"
import LabFocus from "@/features/lab/desktop/LabFocus.vue"
import LabRecentPanel from "@/features/lab/desktop/LabRecentPanel.vue"
import LabSessionTile from "@/features/lab/desktop/LabSessionTile.vue"
import { useUsedOrder } from "@/features/lab/composables/useUsedOrder"
import { TILE, graphHeights, tileColumns } from "@/features/lab/model/labSessions"
import ConnectLine from "@/features/setup/ConnectLine.vue"
import LabStart from "@/features/lab/shared/LabStart.vue"
import InstallsLine from "@/features/setup/installs/InstallsLine.vue"
import LabOffers from "@/features/setup/offers/LabOffers.vue"
import { railCollapsed } from "@/design/split/useRailWidth"
import { ownScreen } from "@/platform/device/pageZoom"
import { useClusterStore } from "@/state/machines/cluster"
import { useI18n } from "@/platform/i18n/i18n"
import { byKeys } from "@/platform/keyboard/focus/stops"
import { lazyView } from "@/platform/pageVersion/lazyView"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

/**
 * The lab on a desktop, one screen with no page scroll: how many creatures work, Graph of
 * everything and, while the rail beside it is collapsed, New session on top; running sessions as tiles, the one used last first, in a region
 * that scrolls with the machines that are away below them, beside the Recent panel. The Previews button turns the tiles'
 * graphs on or off, whatever the number of sessions. A tile opens its
 * session's live graph in place; Esc or ← comes back.
 */
const props = defineProps({
  bench: { type: Object, required: true },
  recent: { type: Object, required: true },
  actions: { type: Object, required: true },
})
defineEmits(["new"])

const LabAwayMachines = lazyView(() => import("@/features/lab/desktop/LabAwayMachines.vue"), { prefetch: false })
const cluster = useClusterStore()

const VIEW_KEY = "kt.lab.view"
const PREVIEWS_KEY = "kt.lab.previews"
/** Windows lower than this start without previews. */
const LOW_WINDOW = 560
const { t } = useI18n()
const live = props.bench.live
const active = computed(() => props.bench.active.value)
const digests = computed(() => props.bench.digests.value)
const sessions = useUsedOrder(
  () => props.bench.sessions.value,
  (s) => digests.value[s.id]?.lastActive,
)
const busy = computed(() => props.bench.busy.value)
const loading = computed(() => props.bench.loading.value)

const labEl = ref(null)
const benchEl = ref(null)
const benchWidth = ref(0)
const focusedId = ref(null)
const menu = ref(null)
const view = ref(readView())
const previews = ref(readPreviews())
let observer = null

const heights = computed(() => graphHeights(sessions.value, tileColumns(benchWidth.value)))
const focused = computed(() => sessions.value.find((s) => s.id === focusedId.value) || null)
// What lies under a graph is drawn again before that leaves.
const over = computed(() => !!focused.value || view.value === "graph")
const covered = ref(over.value)
watch(over, (now) => now || (covered.value = false), { flush: "sync" })
const menuSession = computed(() => (menu.value ? sessions.value.find((s) => s.id === menu.value.id) || null : null))
const menuItems = computed(() => [
  { id: "inside", label: t("lab.menu.inside"), icon: "i-carbon-zoom-in" },
  { id: "open", label: t("lab.session.open"), icon: "i-carbon-chat" },
  { id: "inspector", label: t("lab.menu.inspector"), icon: "i-carbon-radar" },
  { id: "d1", divider: true },
  { id: "stop", label: t("graph.action.stopSession"), icon: "i-carbon-power", danger: true },
])

function readView() {
  try {
    return localStorage.getItem(VIEW_KEY) === "graph" ? "graph" : "bench"
  } catch {
    return "bench"
  }
}

function readPreviews() {
  const saved = readLocalPref(PREVIEWS_KEY)
  return saved ? saved === "on" : ownScreen().height >= LOW_WINDOW
}

function togglePreviews() {
  previews.value = !previews.value
  writeLocalPref(PREVIEWS_KEY, previews.value ? "on" : "off")
}

function toggleGraph() {
  view.value = view.value === "graph" && !focusedId.value ? "bench" : "graph"
  focusedId.value = null
  try {
    localStorage.setItem(VIEW_KEY, view.value)
  } catch {
    /* the view just isn't remembered */
  }
}

function onMenuPick(id) {
  const session = menuSession.value
  menu.value = null
  if (!session) return
  if (id === "inside") focusedId.value = session.id
  else if (id === "open") props.actions.openChat(session)
  else if (id === "inspector") props.actions.openInspector(session)
  else if (id === "stop") props.actions.stop(session)
}

// By keys the focus goes along: to the way back, and from there to the tile.
watch(focusedId, async (now, before) => {
  if (!byKeys() || (now && before)) return
  await nextTick()
  const to = now ? '[data-test="lab-back"]' : `[data-test="lab-tile-${before}"] .kt-row-button`
  labEl.value?.querySelector(to)?.focus()
})

// A session that ends while looked at returns to the bench.
watch(focused, (session) => {
  if (focusedId.value && !session) focusedId.value = null
})

function observe(el) {
  observer?.disconnect()
  if (!el || typeof ResizeObserver === "undefined") return
  observer = new ResizeObserver(([entry]) => {
    benchWidth.value = entry.contentRect.width
  })
  observer.observe(el)
}
watch(benchEl, observe)

// Esc leaves a looked-at session unless a field, dialog or the graph already took it.
function onKeydown(e) {
  if (e.key !== "Escape" || !focusedId.value || e.defaultPrevented) return
  if (e.target?.closest?.("input, textarea, select, [contenteditable='true'], [role='dialog'], .kt-graph-opened")) return
  focusedId.value = null
}

onMounted(() => window.addEventListener("keydown", onKeydown))
onBeforeUnmount(() => {
  window.removeEventListener("keydown", onKeydown)
  observer?.disconnect()
})
</script>

<style scoped>
.kt-lab-under {
  content-visibility: hidden;
}
.kt-lab-zoom-enter-active,
.kt-lab-zoom-leave-active {
  transition:
    opacity 0.18s ease,
    transform 0.18s ease;
}
.kt-lab-zoom-enter-from,
.kt-lab-zoom-leave-to {
  opacity: 0;
  transform: scale(0.98);
}
</style>
