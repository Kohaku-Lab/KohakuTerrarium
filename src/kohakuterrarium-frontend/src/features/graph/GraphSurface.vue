<template>
  <div class="kt-graph-surface kt-tap h-full w-full flex flex-col min-h-0 bg-warm-50 dark:bg-warm-950">
    <GraphToolbar ref="toolbarEl" :store-key="storeKey" :compact="isCompact" @fit="fit" @relayout="relayout" @find="showFound" @quick-add="openQuickAdd" @invite="inviteOpen = true" @new-session="newSessionOpen = true" />

    <div class="flex-1 min-h-0 relative">
      <BusView v-if="view.view === 'bus'" ref="canvasEl" :view="view" :actions="actions" @request-delete="requestDelete()" @menu="openMenu" />
      <component :is="canvasView" v-else :key="view.view" ref="canvasEl" :view="view" :actions="actions" :flow-id="`${flowId}-${view.view}`" @request-delete="requestDelete()" @quick-add="onCanvasQuickAdd" @focus-search="toolbarEl?.focusSearch()" @menu="openMenu" @fit="fit" />
      <div class="absolute inset-x-0 top-2 z-10 flex justify-center pointer-events-none" role="status">
        <span v-if="note" class="kt-text-caption px-2 py-1 rounded bg-warm-200 dark:bg-warm-800 text-warm-700 dark:text-warm-200" data-test="graph-note">{{ note }}</span>
      </div>
    </div>

    <footer class="h-6 [@media(pointer:coarse)]:h-9 shrink-0 flex items-center gap-3 px-2 kt-text-micro font-mono text-warm-500 border-t border-warm-200 dark:border-warm-700 whitespace-nowrap overflow-hidden">
      <span class="flex items-center gap-1 shrink-0"><span class="w-1.5 h-1.5 rounded-full" :class="wsDot" />{{ wsLabel }}</span>
      <span class="shrink-0">{{ t("graph.summary.counts", view.projection.stats) }}</span>
      <button v-if="view.projection.stats.asks" type="button" class="kt-tap-around shrink-0 flex items-center gap-1 px-1.5 rounded bg-amber/15 text-amber-shadow dark:text-amber-light font-medium hover:bg-amber/30" :title="t('graph.asks.next')" data-test="graph-asks-next" @click="showAsking"><span class="kt-text-body" :class="ASKS_SIGN" />{{ t("graph.asks.count", { n: view.projection.stats.asks }) }}</button>
      <span v-if="view.projection.stats.hosts > 1" class="shrink-0">{{ t("lab.count.machines", { n: view.projection.stats.hosts }) }}</span>
      <span v-if="view.isSample" class="px-1.5 rounded bg-amber/15 text-amber-shadow dark:text-amber-light">{{ t("graph.summary.sample") }}</span>
      <span v-if="live.error" class="text-coral truncate">{{ live.error }}</span>
      <span class="flex-1" />
      <span class="hidden xl:inline [@media(pointer:coarse)]:!hidden min-w-0 truncate">{{ t("graph.summary.keys") }}</span>
    </footer>

    <GraphContextMenu v-if="menu" :x="menu.x" :y="menu.y" :flip-y="menu.flipY" :align="menu.align" :title="menu.title" :items="menu.items" @pick="onMenuPick" @close="menu = null" />
    <GraphQuickAdd v-if="quickAdd" :view="view" :actions="actions" :initial-kind="quickAdd.kind" :context="quickAdd.context" @close="quickAdd = null" />
    <GraphInvite v-if="inviteOpen" :view="view" @close="inviteOpen = false" />
    <NewSession v-if="newSessionOpen" silent @close="newSessionOpen = false" />
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, provide, ref, watch } from "vue"

import "@/features/graph/graph.css"
import { ASKS_SIGN } from "@/design/signs"
import BusView from "@/features/graph/views/bus/BusView.vue"
import FlowView from "@/features/graph/views/flow/FlowView.vue"
import NetworkView from "@/features/graph/views/network/NetworkView.vue"
import TiersView from "@/features/graph/views/tiers/TiersView.vue"
import GraphContextMenu from "@/features/graph/canvas/GraphContextMenu.vue"
import { menuItemsFor } from "@/features/graph/canvas/graphMenus"
import { deleteRequestForSelection, sessionStopRequest } from "@/features/graph/details/deleteRequests"
import GraphInvite from "@/features/graph/toolbar/GraphInvite.vue"
import GraphQuickAdd from "@/features/graph/toolbar/GraphQuickAdd.vue"
import GraphToolbar from "@/features/graph/toolbar/GraphToolbar.vue"
import NewSession from "@/features/shell/newSession/NewSession.vue"
import { asksUser } from "@/features/session/model/creatureStatus"
import { makeCreature, saveTeam } from "@/features/shell/rail/studioDoor"
import { useGraphActions } from "@/features/graph/live/useGraphActions"
import { askForLook } from "@/features/looks/choose/asked"
import { useDensity } from "@/platform/device/useDensity"
import { useShellKind } from "@/platform/device/useShellKind"
import { actionMenuItems, isActionMenuId, runActionMenuId } from "@/ext/kinds/actions"
import { graphNodeInfo } from "@/ext/kinds/graphSlots"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { useGraphViewStore } from "@/features/graph/store/view"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  storeKey: { type: String, required: true },
  sessionId: { type: String, default: null },
  lockSession: { type: Boolean, default: false },
})

const { t } = useI18n()
const { isCompact } = useDensity()
const { hasStudio } = useShellKind()
const live = useGraphLiveStore()
const view = useGraphViewStore(props.storeKey)
const actions = useGraphActions(view)
provide("ktGraphSpawnBudget", actions.setSpawnBudget)

const flowId = `kt-graph-${props.storeKey}`
const toolbarEl = ref(null)
const canvasEl = ref(null)
const quickAdd = ref(null)
const inviteOpen = ref(false)
const newSessionOpen = ref(false)
const menu = ref(null)
const CANVAS_VIEWS = { network: NetworkView, flow: FlowView, tiers: TiersView }
const canvasView = computed(() => CANVAS_VIEWS[view.view] || NetworkView)

if (props.sessionId || props.lockSession) view.setSession(props.sessionId, { lock: props.lockSession })
watch(
  () => props.sessionId,
  (id) => {
    if (props.lockSession || id) view.setSession(id, { lock: props.lockSession })
  },
)

const wsDot = computed(() => {
  if (view.isSample) return "bg-amber"
  if (live.wsStatus === "open") return "bg-aquamarine"
  if (live.wsStatus === "closed") return "bg-warm-400"
  return "bg-amber"
})
const wsLabel = computed(() => (view.isSample ? t("graph.summary.sampleData") : t(`graph.ws.${live.wsStatus}`)))

// Said for a moment when a button has nothing to do.
const NOTE_MS = 2000
const note = ref("")
let noteEnds = null
function say(text) {
  clearTimeout(noteEnds)
  note.value = text
  noteEnds = setTimeout(() => (note.value = ""), NOTE_MS)
}
onUnmounted(() => clearTimeout(noteEnds))

function fit() {
  if (canvasEl.value?.fit() === false) say(t("graph.note.fits"))
}

async function relayout() {
  if ((await canvasEl.value?.rearrange()) === false) say(t("graph.note.arranged"))
}

// The question a removal asks, inside the node it is about.
const asked = ref(null)
provide("ktGraphParts", { view, actions, asked, goTo: (id, at) => canvasEl.value?.goTo(id, at) })

// The creature whose question was shown last, and one whose group is being laid out.
let shownAsking = null
let placing = null

/** Open the chat of the next creature that waits for the user, and its group where that is collapsed. */
async function showAsking() {
  const asking = view.projection.creatures.filter(asksUser)
  const next = asking[(asking.findIndex((c) => c.id === shownAsking) + 1) % asking.length]
  if (!next) return
  shownAsking = next.id
  const held = view.projection.groups.find((g) => g.collapsed && g.creatureIds.includes(next.id))
  if (held) view.toggleCollapse(held.id)
  await nextTick()
  view.select("creature", next.id)
  placing = !canvasEl.value?.openNode(next.id) && held ? next.id : null
}
watch(
  () => view.layoutInfo,
  () => {
    if (placing && canvasEl.value?.openNode(placing)) placing = null
  },
  { flush: "post" },
)

/** Bring the next node whose name matches the search into view. */
function showFound() {
  const { nodes, dimmed } = view.projection
  const found = view.search.trim() ? nodes.filter((n) => !dimmed.has(n.id)) : []
  const next = found[(found.findIndex((n) => n.id === view.selection?.id) + 1) % found.length]
  if (!next) return
  view.select(next.kind === "aggregate" ? "group" : next.kind, next.id)
  canvasEl.value?.goTo(next.id)
}

function askToStop(session, at) {
  const request = sessionStopRequest(view, actions, t, session)
  if (request) canvasEl.value?.showCard(at, { request })
}

function requestDelete(at = null) {
  // One that did not come back is dismissed instead, in its details.
  if (view.selected?.item?.notBack) return void canvasEl.value?.openNode(view.selection.id, "details")
  const request = deleteRequestForSelection(view, actions, t)
  if (!request) return
  const { id } = view.selection
  if (canvasEl.value?.openNode(id, "details")) asked.value = { id, request }
  else canvasEl.value?.showCard(at, { id, request })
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
  // Phones have no Studio.
  const own = menuItemsFor(target, view, t).filter((item) => hasStudio.value || item.id !== "make-creature")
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

function showDetails(at, tab = "details") {
  const id = view.selection?.id
  if (!canvasEl.value?.openNode(id, tab)) canvasEl.value?.showCard(at, { id })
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
      return showDetails(at, "chat")
    case "open-tab":
      return openTabFor(target)
    case "inspect":
      return actions.openInspector(target.kind === "group" ? item.key : target.kind === "pane" ? item.id : item.sessionId)
    case "make-creature":
      return makeCreature(item.sessionId, item.id)
    case "save-team":
      return saveTeam(target.kind === "group" ? item.key : item.id)
    case "interrupt":
    case "start":
    case "stop":
      return actions[id](item)
    case "rename":
      return target.kind === "channel" ? actions.renameChannel(item) : actions.renameCreature(item)
    case "look":
      return askForLook(item.sessionId, item)
    case "bud":
      return actions.becomeTwo(item)
    case "give-back":
      return actions.giveBack(item)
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
      return relayout()
  }
}

onMounted(() => live.acquire())
onUnmounted(() => live.release())
</script>
