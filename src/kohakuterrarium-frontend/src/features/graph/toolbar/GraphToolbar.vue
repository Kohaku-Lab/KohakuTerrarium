<template>
  <div role="group" :aria-label="t('graph.tab.title')" class="kt-graph-toolbar border-b border-warm-200 dark:border-warm-700">
    <div class="flex flex-wrap items-center gap-2 px-2 py-1.5">
      <select v-if="!view.lockedSession" id="graph-scope" v-model="scope" class="kt-graph-select w-40" :title="t('graph.toolbar.scope')">
        <option value="">{{ t("graph.toolbar.allSessions", { n: view.model.sessions.length }) }}</option>
        <option v-for="s in view.model.sessions" :key="s.id" :value="s.id">{{ s.name }} · {{ s.creatureIds.length }}</option>
      </select>

      <div class="flex rounded-md border border-warm-200 dark:border-warm-700 overflow-hidden" role="radiogroup" :aria-label="t('graph.toolbar.view')">
        <button v-for="m in viewModes" :key="m.id" role="radio" :aria-checked="view.view === m.id" :aria-label="m.label" class="h-7 px-2 kt-text-body flex items-center gap-1" :class="view.view === m.id ? 'bg-iolite text-white' : 'text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800'" :title="`${m.label}: ${m.hint}`" @click="view.view = m.id">
          <span :class="m.icon" /><span v-if="!compact" class="whitespace-nowrap" :class="view.view === m.id ? '' : 'kt-graph-toolbar-roomy'">{{ m.label }}</span>
        </button>
      </div>

      <select id="graph-group-by" v-model="view.groupBy" class="kt-graph-select" :title="t('graph.toolbar.groupBy')">
        <option v-for="g in groupModes" :key="g" :value="g">{{ t(`graph.groupBy.${g}`) }}</option>
      </select>

      <div ref="displayEl" class="relative flex">
        <button class="kt-graph-chip" :class="displayOpen ? 'kt-graph-chip--on' : ''" :aria-expanded="displayOpen" aria-haspopup="menu" :title="t('graph.toolbar.displayHint')" data-test="graph-display" @click="displayOpen = !displayOpen">
          <span class="i-carbon-view" />{{ t("graph.toolbar.display") }}
          <span v-if="layerDefs.length" class="text-warm-500 tabular-nums">{{ shownLayers }}/{{ layerDefs.length }}</span>
          <span :class="displayOpen ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" />
        </button>
        <div v-if="displayOpen" ref="displayMenuEl" role="menu" :aria-label="t('graph.toolbar.display')" class="absolute left-0 top-full mt-1 z-30 min-w-60 rounded-lg border border-solid border-warm-200 dark:border-warm-700 bg-white dark:bg-warm-900 shadow-lg p-1 flex flex-col">
          <button v-for="layer in layerDefs" :key="layer.id" role="menuitemcheckbox" :aria-checked="!!view.layers[layer.id]" :data-layer="layer.id" class="kt-graph-menu-row" @click="view.toggleLayer(layer.id)">
            <span class="shrink-0" :class="view.layers[layer.id] ? CHECKED : 'i-carbon-checkbox text-warm-400'" />
            <svg width="24" height="10" class="shrink-0" aria-hidden="true">
              <line x1="1" y1="5" x2="23" y2="5" :stroke="layer.color" stroke-width="2" :stroke-dasharray="layer.dash" />
            </svg>
            <span>{{ layer.label }}</span>
          </button>
          <div v-for="choice in choices" :key="choice.id" role="group" :aria-label="choice.title" :title="choice.title" class="flex flex-col" :class="divided">
            <button v-for="option in choice.options" :key="option.id" role="menuitemradio" :aria-checked="option.id === choice.value" :data-option="`${choice.id}:${option.id}`" class="kt-graph-menu-row" @click="choice.pick(option.id)">
              <span class="shrink-0" :class="option.id === choice.value ? 'i-carbon-radio-button-checked text-iolite dark:text-iolite-light' : 'i-carbon-radio-button text-warm-400'" />
              <span>{{ option.label }}</span>
            </button>
          </div>
          <div :class="divided">
            <button v-if="view.view !== 'bus'" role="menuitemcheckbox" :aria-checked="view.minimap" data-option="minimap" class="kt-graph-menu-row w-full" @click="view.minimap = !view.minimap">
              <span class="shrink-0" :class="view.minimap ? CHECKED : 'i-carbon-checkbox text-warm-400'" />
              <span>{{ t("graph.toolbar.minimapShown") }}</span>
            </button>
            <select v-if="!view.lockedSession" id="graph-sample" v-model="sampleValue" class="kt-graph-select w-full my-1" :title="t('graph.toolbar.sampleHint')">
              <option value="">{{ t("graph.toolbar.live") }}</option>
              <option v-for="p in samplePresets" :key="p" :value="p">{{ t("graph.toolbar.sample", { name: p }) }}</option>
            </select>
          </div>
        </div>
      </div>

      <div class="kt-graph-toolbar-search relative flex-1 min-w-28 max-w-64">
        <span class="i-carbon-search absolute left-2 top-1/2 -translate-y-1/2 kt-text-body text-warm-400" />
        <input id="graph-search" ref="searchEl" v-model="view.search" class="kt-graph-select w-full !pl-6.5" :placeholder="t('graph.toolbar.searchShort')" :title="t('graph.toolbar.search')" :aria-label="t('graph.toolbar.search')" @keydown.escape="leaveSearch" @keydown.enter="$event.isComposing || $emit('find')" />
      </div>

      <div class="ml-auto flex items-center gap-2 shrink-0">
        <button class="kt-graph-chip" :class="view.focusMode ? 'kt-graph-chip--on' : ''" :aria-pressed="view.focusMode" :aria-label="t('graph.toolbar.focus')" :title="t('graph.toolbar.focusHint')" @click="view.focusMode = !view.focusMode">
          <span class="i-carbon-center-circle" /><span class="kt-graph-toolbar-roomy">{{ t("graph.toolbar.focus") }}</span>
        </button>
        <button class="kt-graph-action" :title="t('graph.toolbar.relayout')" @click="$emit('relayout')"><span class="i-carbon-renew" /></button>
        <button class="kt-graph-action" :title="t('graph.toolbar.fit')" @click="$emit('fit')"><span class="i-carbon-fit-to-screen" /></button>
        <LessonEntry id="graph" :busy="view.isSample" />
        <div class="relative">
          <button class="kt-graph-action kt-graph-action--primary" data-control="graph.add" :aria-expanded="addOpen" @click="addOpen = !addOpen"><span class="i-carbon-add" />{{ compact ? "" : t("graph.toolbar.add") }}</button>
          <div v-if="addOpen" class="absolute right-0 top-full mt-1 z-30 min-w-44 rounded-lg border border-solid border-warm-200 dark:border-warm-700 bg-white dark:bg-warm-900 shadow-lg py-1" @mouseleave="addOpen = false">
            <button v-for="item in addItems" :key="item.id" class="w-full text-left px-3 py-1.5 kt-text-body flex items-center gap-2 hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-40" :disabled="item.disabled" :data-control="item.id === 'creature' ? 'graph.add-creature' : null" @click="pickAdd(item.id)"><span :class="item.icon" />{{ item.label }}</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import { EDGE_COLOR } from "@/features/graph/graphTheme"
import { EDGE_STYLES, GROUP_MODES, VIEW_LAYERS, useGraphViewStore } from "@/features/graph/store/view"
import { SAMPLE_PRESETS } from "@/features/graph/model/data/sample"
import { PRIVILEGED_LINK_MODES } from "@/features/graph/model/views/flow"
import LessonEntry from "@/features/pointing/lessons/LessonEntry.vue"
import { toCanvas } from "@/features/graph/canvas/opened/toCanvas"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  storeKey: { type: String, required: true },
  compact: { type: Boolean, default: false },
})
const emit = defineEmits(["fit", "relayout", "quick-add", "invite", "new-session", "find"])

const { t } = useI18n()
const view = useGraphViewStore(props.storeKey)
const addOpen = ref(false)
const searchEl = ref(null)

const CHECKED = "i-carbon-checkbox-checked text-iolite dark:text-iolite-light"
const divided = "mt-1 pt-1 border-t border-warm-200 dark:border-warm-700"
const groupModes = GROUP_MODES
const samplePresets = Object.keys(SAMPLE_PRESETS)

const scope = computed({
  get: () => view.effectiveSessionId || "",
  set: (id) => view.setSession(id || null),
})

const sampleValue = computed({
  get: () => view.sample || "",
  set: (value) => {
    view.sample = value || null
    view.setSession(null)
  },
})

const viewModes = computed(() => [
  { id: "network", label: t("graph.view.network"), icon: "i-carbon-network-3", hint: t("graph.view.networkHint") },
  { id: "flow", label: t("graph.view.flow"), icon: "i-carbon-flow", hint: t("graph.view.flowHint") },
  { id: "tiers", label: t("graph.view.tiers"), icon: "i-carbon-tree-view-alt", hint: t("graph.view.tiersHint") },
  { id: "bus", label: t("graph.view.bus"), icon: "i-carbon-table-split", hint: t("graph.view.busHint") },
])

const LAYER_LINES = {
  channels: { color: EDGE_COLOR.channel },
  wires: { color: EDGE_COLOR.wire },
  lineage: { color: EDGE_COLOR.lineage, dash: "2 4" },
  buds: { color: EDGE_COLOR.lineage, dash: "2 4" },
  privilegedListen: { color: EDGE_COLOR.control },
  privilegedSend: { color: EDGE_COLOR.control },
  direct: { color: EDGE_COLOR.direct, dash: "6 2 2 2" },
}

const layerDefs = computed(() => (VIEW_LAYERS[view.view] || []).map((id) => ({ id, label: t(`graph.layer.${id}`), ...LAYER_LINES[id] })))
const shownLayers = computed(() => layerDefs.value.filter((l) => view.layers[l.id]).length)

// The settings of the shown view of which one option holds at a time.
const choices = computed(() => {
  const labelled = (ids, key) => ids.map((id) => ({ id, label: t(`${key}.${id}`) }))
  const found = []
  if (view.view === "network" && view.layers.channels)
    found.push({
      id: "channels",
      title: t("graph.toolbar.channelModeHint"),
      value: view.channelMode,
      options: [
        { id: "node", label: t("graph.toolbar.channelHubs") },
        { id: "inline", label: t("graph.toolbar.channelInline") },
      ],
      pick: (id) => (view.channelMode = id),
    })
  if (view.view === "network" || view.view === "flow") found.push({ id: "edges", title: t("graph.toolbar.edgeStyle"), value: view.edgeStyle, options: labelled(EDGE_STYLES, "graph.edgeStyle"), pick: (id) => (view.edgeStyle = id) })
  if (view.view === "flow") found.push({ id: "privileged", title: t("graph.toolbar.privilegedLinks"), value: view.privilegedLinks, options: labelled(PRIVILEGED_LINK_MODES, "graph.privilegedLinks"), pick: (id) => (view.privilegedLinks = id) })
  return found
})

const displayOpen = ref(false)
const displayEl = ref(null)
const displayMenuEl = ref(null)
useLayer(displayMenuEl, { close: () => (displayOpen.value = false), menu: true })

function closeOutside(event) {
  if (displayOpen.value && !displayEl.value?.contains(event.target)) displayOpen.value = false
}

onMounted(() => document.addEventListener("pointerdown", closeOutside))
onBeforeUnmount(() => document.removeEventListener("pointerdown", closeOutside))

const addItems = computed(() => [
  { id: "creature", label: t("graph.action.addCreature"), icon: "i-carbon-bot", disabled: !view.model.sessions.length || view.isSample },
  { id: "channel", label: t("graph.action.addChannel"), icon: "i-carbon-flow-stream", disabled: !view.model.sessions.length || view.isSample },
  { id: "guest", label: t("programs.title"), icon: "i-carbon-partnership" },
  { id: "session", label: t("graph.action.newSession"), icon: "i-carbon-network-4", disabled: view.lockedSession },
])

function pickAdd(id) {
  addOpen.value = false
  if (id === "session") emit("new-session")
  else if (id === "guest") emit("invite")
  else emit("quick-add", id)
}

/** Empty the search and give the keys back to the canvas. */
function leaveSearch(event) {
  view.search = ""
  toCanvas(event.target)
}

defineExpose({ focusSearch: () => searchEl.value?.focus() })
</script>
