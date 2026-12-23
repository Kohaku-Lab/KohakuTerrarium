<template>
  <div class="kt-graph-surface h-full w-full flex flex-col min-h-0 bg-warm-50 dark:bg-warm-950">
    <GraphToolbar ref="toolbarEl" :store-key="storeKey" :compact="isCompact" @fit="fit" @quick-add="openQuickAdd" @invite="inviteOpen = true" @new-session="newSessionOpen = true" />

    <div class="flex-1 min-h-0 flex relative">
      <div class="flex-1 min-w-0 relative">
        <BusView v-if="view.view === 'bus'" :view="view" :actions="actions" @open-chat="openChat" @request-delete="requestDelete()" @menu="openMenu" />
        <component :is="canvasView" v-else :key="view.view" ref="canvasEl" :view="view" :actions="actions" :flow-id="`${flowId}-${view.view}`" v-bind="view.view === 'network' ? { inPlace } : {}" @open-chat="openChat" @request-delete="requestDelete()" @quick-add="onCanvasQuickAdd" @focus-search="toolbarEl?.focusSearch()" @menu="openMenu" />
        <button v-if="!dockOpen && !inPlace" class="absolute top-2 right-2 kt-graph-action bg-warm-50 dark:bg-warm-950" :title="t('graph.dock.open')" @click="dockOpen = true"><span class="i-carbon-side-panel-open" /></button>
      </div>
      <div v-if="dockOpen && !inPlace" class="border-l border-warm-200 dark:border-warm-700 min-h-0" :class="isCompact ? 'absolute inset-x-0 bottom-0 h-[65%] border-t z-20 shadow-lg' : 'shrink-0'" :style="isCompact ? null : { width: `${dockWidth}px` }">
        <div v-if="!isCompact" class="absolute top-0 bottom-0 w-1.5 -ml-0.75 cursor-col-resize z-10 hover:bg-iolite/30" :style="{ right: `${dockWidth - 3}px` }" @pointerdown="startResize" />
        <GraphDock ref="dockEl" :view="view" :actions="actions" @close="dockOpen = false" @quick-add="openQuickAdd" @new-session="newSessionOpen = true" />
      </div>
    </div>

    <footer class="h-6 shrink-0 flex items-center gap-3 px-2 text-[10px] font-mono text-warm-500 border-t border-warm-200 dark:border-warm-700 whitespace-nowrap overflow-hidden">
      <span class="flex items-center gap-1 shrink-0"><span class="w-1.5 h-1.5 rounded-full" :class="wsDot" />{{ wsLabel }}</span>
      <span class="shrink-0">{{ t("graph.summary.counts", view.projection.stats) }}</span>
      <span v-if="view.projection.stats.hosts > 1" class="shrink-0">{{ t("graph.summary.hosts", { n: view.projection.stats.hosts }) }}</span>
      <span v-if="view.layoutInfo && view.view !== 'bus'" class="min-w-0 truncate" :title="layoutTitle">{{ t("graph.summary.layout", { name: view.layoutInfo.chosen, crossings: view.layoutInfo.metrics.crossings, hits: view.layoutInfo.metrics.nodeHits, labels: view.layoutInfo.metrics.labelHits ?? 0 }) }}</span>
      <span v-if="view.isSample" class="px-1.5 rounded bg-amber/15 text-amber-shadow dark:text-amber-light">{{ t("graph.summary.sample") }}</span>
      <span v-if="live.error" class="text-coral truncate">{{ live.error }}</span>
      <span class="flex-1" />
      <span class="hidden xl:inline shrink-0">{{ t("graph.summary.keys") }}</span>
    </footer>

    <GraphContextMenu v-if="menu" :x="menu.x" :y="menu.y" :flip-y="menu.flipY" :align="menu.align" :title="menu.title" :items="menu.items" @pick="onMenuPick" @close="menu = null" />
    <GraphQuickAdd v-if="quickAdd" :view="view" :actions="actions" :initial-kind="quickAdd.kind" :context="quickAdd.context" @close="quickAdd = null" />
    <GraphInvite v-if="inviteOpen" :view="view" @close="inviteOpen = false" />
    <NewSession v-if="newSessionOpen" silent @close="newSessionOpen = false" />
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, provide, ref, watch } from "vue"

import "@/features/graph/graph.css"
import BusView from "@/features/graph/views/bus/BusView.vue"
import FlowView from "@/features/graph/views/flow/FlowView.vue"
import NetworkView from "@/features/graph/views/network/NetworkView.vue"
import TiersView from "@/features/graph/views/tiers/TiersView.vue"
import GraphContextMenu from "@/features/graph/canvas/GraphContextMenu.vue"
import { menuItemsFor } from "@/features/graph/canvas/graphMenus"
import GraphDock from "@/features/graph/dock/GraphDock.vue"
import { deleteRequestForSelection, sessionStopRequest } from "@/features/graph/dock/details/deleteRequests"
import GraphInvite from "@/features/graph/toolbar/GraphInvite.vue"
import GraphQuickAdd from "@/features/graph/toolbar/GraphQuickAdd.vue"
import GraphToolbar from "@/features/graph/toolbar/GraphToolbar.vue"
import NewSession from "@/features/shell/newSession/NewSession.vue"
import { useGraphActions } from "@/features/graph/live/useGraphActions"
import { useDensity } from "@/platform/device/useDensity"
import { actionMenuItems, isActionMenuId, runActionMenuId } from "@/ext/kinds/actions"
import { graphNodeInfo } from "@/ext/kinds/graphSlots"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { useGraphViewStore } from "@/features/graph/store/view"
import { useI18n } from "@/platform/i18n/i18n"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const props = defineProps({
  storeKey: { type: String, required: true },
  sessionId: { type: String, default: null },
  lockSession: { type: Boolean, default: false },
  embeddedChat: { type: Boolean, default: true },
})
const emit = defineEmits(["open-chat"])

const DOCK_WIDTH_KEY = "kt.graph.dockWidth"

const { t } = useI18n()
const { isCompact } = useDensity()
const live = useGraphLiveStore()
const view = useGraphViewStore(props.storeKey)
const actions = useGraphActions(view)
provide("ktGraphSpawnBudget", actions.setSpawnBudget)

const flowId = `kt-graph-${props.storeKey}`
const toolbarEl = ref(null)
const canvasEl = ref(null)
const dockEl = ref(null)
const dockOpen = ref(!isCompact.value && props.embeddedChat)
const DOCK_DEFAULT = 300
const DOCK_MIN = 240
const DOCK_MAX = 720
const dockWidth = ref(readLocalJsonPref(DOCK_WIDTH_KEY, DOCK_DEFAULT) || DOCK_DEFAULT)
const quickAdd = ref(null)
const inviteOpen = ref(false)
const newSessionOpen = ref(false)
const menu = ref(null)
const CANVAS_VIEWS = { network: NetworkView, flow: FlowView, tiers: TiersView }
// The network view shows chat and details in its nodes; a narrow page keeps the sheet.
const inPlace = computed(() => view.view === "network" && !isCompact.value)
const canvasView = computed(() => CANVAS_VIEWS[view.view] || NetworkView)

if (props.sessionId || props.lockSession) view.setSession(props.sessionId, { lock: props.lockSession })
watch(
  () => props.sessionId,
  (id) => {
    if (props.lockSession || id) view.setSession(id, { lock: props.lockSession })
  },
)

watch(
  () => view.selection,
  (sel) => {
    if (sel && !isCompact.value) dockOpen.value = true
  },
)

const wsDot = computed(() => {
  if (view.isSample) return "bg-amber"
  if (live.wsStatus === "open") return "bg-aquamarine"
  if (live.wsStatus === "closed") return "bg-warm-400"
  return "bg-amber"
})
const layoutTitle = computed(() => (view.layoutInfo?.tried || []).map((c) => (c.metrics ? `${c.name}: cost ${c.metrics.cost}, ${c.metrics.crossings} crossings, ${c.metrics.merged}px shared by unrelated edges, ${c.metrics.nodeHits} through nodes, length ${c.metrics.length} (ink ${c.metrics.ink}), ${c.metrics.width}×${c.metrics.height} (aspect ${c.metrics.aspect} vs view ${view.viewportAspect})` : `${c.name}: ${c.error}`)).join("\n"))
const wsLabel = computed(() => (view.isSample ? t("graph.summary.sampleData") : t(`graph.ws.${live.wsStatus}`)))

function fit() {
  canvasEl.value?.fit()
}

// The question a removal asks, inside the node it is about.
const asked = ref(null)
provide("ktGraphParts", { view, actions, asked })

function openChat() {
  if (inPlace.value && canvasEl.value?.openNode()) return
  if (!props.embeddedChat) {
    emit("open-chat", view.selected)
    return
  }
  dockOpen.value = true
  requestAnimationFrame(() => dockEl.value?.openChat())
}

function askToStop(session, at) {
  const request = sessionStopRequest(view, actions, t, session)
  if (inPlace.value) return canvasEl.value?.showCard(at, { request })
  dockOpen.value = true
  requestAnimationFrame(() => dockEl.value?.ask(request))
}

function requestDelete(at = null) {
  if (inPlace.value) {
    const request = deleteRequestForSelection(view, actions, t)
    if (!request) return
    if (view.selection.kind === "group") return canvasEl.value?.showCard(at, { id: view.selection.id, request })
    asked.value = { id: view.selection.id, request }
    canvasEl.value?.openNode(view.selection.id, "details")
    return
  }
  dockOpen.value = true
  requestAnimationFrame(() => dockEl.value?.requestDelete())
}

function openQuickAdd(kind) {
  if (view.isSample || !view.model.sessions.length) {
    newSessionOpen.value = true
    return
  }
  quickAdd.value = { kind: kind || "creature", context: null }
}

function onCanvasQuickAdd({ context }) {
  if (view.isSample) return
  quickAdd.value = { kind: context?.handle === "send" ? "channel" : "creature", context }
}

function menuTitle(target) {
  if (target.kind === "creature" || target.kind === "channel") return target.item.name
  if (target.kind === "group") return target.item.label
  if (target.kind === "edge") return t(`graph.edge.kind.${target.item.kind}`)
  return ""
}

function actionTarget(target) {
  if (target.kind === "edge") return "graph-edge"
  return ["creature", "channel", "group"].includes(target.kind) ? "graph-node" : ""
}

// Read-only description of the clicked node or edge handed to extension actions.
const actionContext = (target) => graphNodeInfo(target.kind, target.item)

// The one session on the canvas; its own actions are in the menu of the empty canvas.
const shownSession = computed(() => {
  const { sessions } = view.model
  return sessions.find((s) => s.id === view.effectiveSessionId) || (sessions.length === 1 ? sessions[0] : null)
})

function openMenu({ target: clicked, ...anchor }) {
  const target = clicked.kind === "pane" ? { ...clicked, item: shownSession.value } : clicked
  const own = menuItemsFor(target, view, t)
  const extra = actionTarget(target) ? actionMenuItems(actionTarget(target)) : []
  const items = extra.length && own.length ? [...own, { id: "ext-divider", divider: true }, ...extra] : [...own, ...extra]
  if (items.length) menu.value = { ...anchor, target, items, title: menuTitle(target) }
}

function creatureTabKey(c) {
  const session = view.model.sessions.find((s) => s.id === c.sessionId)
  return c.root && session?.creatureIds.length > 1 ? "root" : c.name
}

function openTabFor(target) {
  if (target.kind === "creature") actions.openChatTab(target.item.sessionId, creatureTabKey(target.item))
  else if (target.kind === "channel") actions.openChatTab(target.item.sessionId, `ch:${target.item.name}`)
  else if (target.kind === "group") actions.openChatTab(target.item.key)
  else if (target.kind === "pane") actions.openChatTab(target.item.id)
}

function showDetails(at) {
  if (inPlace.value) {
    if (!canvasEl.value?.openNode(view.selection?.id, "details")) canvasEl.value?.showCard(at, { id: view.selection?.id })
    return
  }
  dockOpen.value = true
  requestAnimationFrame(() => dockEl.value?.showDetails())
}

function onMenuPick(id) {
  const target = menu.value?.target
  const at = menu.value && { x: menu.value.x, y: menu.value.y }
  menu.value = null
  if (!target) return
  if (isActionMenuId(id)) return runActionMenuId(id, { target: actionTarget(target), ...actionContext(target) })
  const item = target.item
  switch (id) {
    case "chat":
      return openChat()
    case "open-tab":
      return openTabFor(target)
    case "inspect":
      return actions.openInspector(target.kind === "group" ? item.key : target.kind === "pane" ? item.id : item.sessionId)
    case "interrupt":
    case "start":
    case "stop":
      return actions[id](item)
    case "new-channel-from":
      quickAdd.value = { kind: "channel", context: { creatureId: item.id, handle: "send" } }
      return
    case "new-creature-wired":
      quickAdd.value = { kind: "creature", context: { creatureId: item.id, handle: "wire" } }
      return
    case "focus":
      view.focusMode = true
      return
    case "details":
      return showDetails(at)
    case "wire-payload":
      return actions.updateWire(item, { withContent: item.withContent === false, prompt: item.prompt || "" })
    case "wire-reverse":
      return actions.reverseWire(item)
    case "remove":
      return requestDelete(at)
    case "stop-session":
      return target.kind === "pane" ? askToStop(item, at) : requestDelete(at)
    case "toggle-collapse":
      return view.toggleCollapse(item.id)
    case "focus-session":
      return view.setSession(item.key)
    case "add-creature":
    case "add-channel":
      return openQuickAdd(id === "add-creature" ? "creature" : "channel")
    case "invite":
      inviteOpen.value = true
      return
    case "fit":
      return fit()
    case "relayout":
      return view.relayout()
  }
}

function startResize(e) {
  const startX = e.clientX
  const startWidth = dockWidth.value
  const move = (ev) => {
    dockWidth.value = Math.min(DOCK_MAX, Math.max(DOCK_MIN, startWidth + (startX - ev.clientX)))
  }
  const up = () => {
    window.removeEventListener("pointermove", move)
    window.removeEventListener("pointerup", up)
    writeLocalJsonPref(DOCK_WIDTH_KEY, dockWidth.value)
  }
  window.addEventListener("pointermove", move)
  window.addEventListener("pointerup", up)
}

onMounted(() => live.acquire())
onUnmounted(() => live.release())
</script>
