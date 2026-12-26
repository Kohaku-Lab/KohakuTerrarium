<template>
  <!-- Readers give the arrow keys to what is focused inside an application, and only to a role that takes them. -->
  <div class="h-full w-full" role="application" :aria-label="t('keys.graph')">
    <div ref="rootEl" class="kt-graph-canvas relative h-full w-full outline-none" :class="arrived ? '' : 'is-arriving'" role="toolbar" tabindex="0" :aria-label="t(`graph.view.${view.view}`)" :aria-description="t('keys.graphHow')" :aria-roledescription="t('keys.graph')" @keydown="onKeydown" @focusin="onFocusin" @dragstart="onNativeDrag" @pointerdown.capture="onPress">
      <VueFlow :id="flowId" :nodes="shownNodes" :edges="shownEdges" :node-types="nodeTypes" :edge-types="edgeTypes" :style="{ zoom: 1 / pageZoom }" :min-zoom="ZOOM.min * pageZoom" :max-zoom="ZOOM.max * pageZoom" disable-keyboard-a11y :delete-key-code="null" :selection-key-code="null" :multi-selection-key-code="null" :nodes-connectable="connectable" :only-render-visible-elements="nodes.length > 160" :is-valid-connection="isValidConnection" :connection-radius="28" :node-drag-threshold="STILL / viewport.zoom" :pane-click-distance="STILL" :elevate-edges-on-select="elevate && !anyOpen" :elevate-nodes-on-select="elevate" @node-click="onNodeClick" @node-double-click="onNodeDoubleClick" @node-context-menu="onNodeContextMenu" @node-mouse-enter="({ node }) => point(node.type === 'group' ? null : node.id)" @node-mouse-leave="point(null)" @edge-click="onEdgeClick" @edge-context-menu="onEdgeContextMenu" @edge-mouse-enter="onEdgePoint" @edge-mouse-move="onEdgePoint" @edge-mouse-leave="onEdgePoint(null)" @pane-click="onPaneClick" @pane-context-menu="onPaneContextMenu" @node-drag-start="onNodeDragStart" @node-drag="onNodeDrag" @node-drag-stop="onNodeDragStop" @connect="onConnect" @connect-start="onConnectStart" @connect-end="onConnectEnd">
        <template #zoom-pane><slot name="zoom" /></template>
        <Background :pattern-color="canvasColors.grid" :gap="22" :size="1.2" aria-hidden="true" />
        <Controls position="bottom-left" :class="covered ? 'is-covered' : ''" :show-interactive="false" />
        <MiniMap v-if="view.minimap && nodes.length > 1" position="bottom-right" :width="MAP.width * pageZoom" :height="MAP.height * pageZoom" pannable zoomable :node-color="minimapColor" :node-stroke-width="0" :mask-color="canvasColors.mask" aria-hidden="true" />
      </VueFlow>
      <slot />
      <div v-if="words.length" class="kt-graph-pull-words kt-graph-line-words" aria-hidden="true" :style="beside(pointed.point)" data-test="graph-line-words">
        <span v-for="line in words" :key="line">{{ line }}</span>
      </div>
      <button v-if="view.minimap && nodes.length > 1" class="kt-graph-minimap-hide absolute z-10 w-5 h-5 flex items-center justify-center rounded bg-warm-100/90 dark:bg-warm-800/90 text-warm-500 hover:text-iolite" :title="t('graph.toolbar.hideMinimap')" @click="view.setMinimap(false)"><span class="i-carbon-close kt-text-caption" /></button>
      <div v-if="layoutError" class="absolute top-2 left-1/2 -translate-x-1/2 kt-text-caption px-2 py-1 rounded bg-coral/15 text-coral-shadow dark:text-coral-light">{{ layoutError }}</div>
      <div v-if="!nodes.length && !layoutError" class="absolute inset-0 flex flex-col items-center justify-center gap-2 kt-text-body text-warm-500 pointer-events-none">
        <span class="i-carbon-network-3 text-3xl text-warm-400" />
        <span>{{ t(arranging ? "graph.empty.drawing" : "graph.empty.title") }}</span>
        <span v-if="!arranging && !view.lockedSession" class="kt-text-caption text-warm-400">{{ t("graph.empty.hint") }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, markRaw, nextTick, onBeforeUnmount, onMounted, provide, ref, shallowRef, watch } from "vue"
import { VueFlow } from "@vue-flow/core"
import { Background } from "@vue-flow/background"
import { Controls } from "@vue-flow/controls"
import { MiniMap } from "@vue-flow/minimap"

import { useOwnFlow } from "@/design/dom/ownFlow"
import GraphEdge from "@/features/graph/canvas/edges/GraphEdge.vue"
import { connectionIntent } from "@/features/graph/live/useGraphActions"
import { useThemeStore } from "@/platform/prefs/theme"
import { buttonMenuAnchor, contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import { useI18n } from "@/platform/i18n/i18n"
import { GEM } from "@/design/format/colors"
import { shownStatus } from "@/state/sessions/members/creatureStatus"
import { lineNear } from "@/features/graph/model/layout/route/near"
import { FIT_MAX, FIT_PAD, fitViewport } from "@/features/graph/model/views/fit"
import { useElements } from "@/features/graph/views/shared/useElements"
import { useNodeKeys } from "@/features/graph/views/shared/useNodeKeys"
import { usePinch } from "@/features/graph/views/shared/usePinch"
import { useTyping } from "@/features/graph/views/shared/useTyping"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"
import { moveFor } from "@/platform/device/motion"
import { ownPx, ownRect, pageZoom } from "@/platform/device/pageZoom"

const props = defineProps({
  flowId: { type: String, required: true },
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
  nodes: { type: Array, required: true },
  edges: { type: Array, required: true },
  nodeTypes: { type: Object, required: true },
  fitSignal: { type: Number, default: 0 },
  // `{keep, back}` of useViewLayout: the picture this view is left with, for when it is chosen again.
  picture: { type: Object, default: null },
  layoutEnds: { type: Number, default: 0 },
  layoutError: { type: String, default: "" },
  // There is something to show; its places are not known yet.
  arranging: { type: Boolean, default: false },
  connectable: { type: Boolean, default: false },
  // What is selected lies above the rest.
  elevate: { type: Boolean, default: true },
  // (edge id) => what the line under the pointer says of itself, line by line.
  lineWords: { type: Function, required: true },
  // Room to keep in view over the nodes, in units of the graph.
  above: { type: Number, default: 0 },
  fitMinZoom: { type: Number, default: 0.55 },
})
const emit = defineEmits(["request-delete", "quick-add", "open-chat", "focus-search", "menu", "hover", "hover-edge", "pane-click", "show-card", "fit", "pinch"])

const { t } = useI18n()
const theme = useThemeStore()
const { findEdge, findNode, fitView, getNodes, getViewport, project, screenToFlowCoordinate, setViewport, viewport } = useOwnFlow(props.flowId)
const edgeTypes = { graph: markRaw(GraphEdge) }

// SVG presentation attributes cannot read CSS variables, so the warm-scale values are passed directly.
const canvasColors = computed(() => (theme.dark ? { grid: "#3A3632", mask: "rgba(26, 24, 22, 0.7)" } : { grid: "#C5BFB7", mask: "rgba(239, 236, 231, 0.7)" }))

// How far a hand may slip on the screen, in px, and it is still a click.
const STILL = 4

const ZOOM = { min: 0.1, max: 2 }
const MAP = { width: 200, height: 150 }

const rootEl = ref(null)
const { namedNodes, namedLines, onKey, onFocusin } = useNodeKeys({ el: rootEl, view: props.view, nodes: () => props.nodes, edges: () => props.edges, lineWords: (id) => props.lineWords(id), open: (id) => emit("open-chat", id), reveal: (boxOf) => reveal(boxOf), t })
const { shownNodes, shownEdges } = useElements({ nodes: () => namedNodes.value, edges: () => namedLines.value, findNode, findEdge })
usePinch({ el: rootEl, getViewport, setViewport, limits: ZOOM, began: () => emit("pinch") })
// The area of a port for a finger follows the zoom (see graph.css).
watch([rootEl, () => viewport.value.zoom], ([el, zoom]) => el?.style.setProperty("--kt-graph-zoom", zoom))
// Selected text around a port is not dragged when a line is pulled from it.
const onNativeDrag = (e) => e.target.closest?.(".vue-flow__handle") && e.preventDefault()
// A page made larger or smaller takes its graph along.
watch(
  pageZoom,
  (now, before) => {
    const { x, y, zoom } = getViewport()
    const by = now / before
    setViewport({ x: x * by, y: y * by, zoom: zoom * by })
  },
  { flush: "post" },
)
const canvasSize = shallowRef({ width: 0, height: 0 })
// The corner of the zoom buttons, their margin included; they are larger for a finger.
const zoomCorner = shallowRef({ width: 0, height: 0 })
function measureCorner() {
  const canvas = ownRect(rootEl.value.getBoundingClientRect())
  const buttons = rootEl.value.querySelector(".vue-flow__controls")?.getBoundingClientRect()
  if (buttons) zoomCorner.value = { width: ownPx(buttons.right) - canvas.left, height: canvas.bottom - ownPx(buttons.top) }
}
const keyboard = useSoftKeyboard()
useTyping({ el: rootEl, size: canvasSize, open: keyboard.isOpen, getViewport, setViewport })

let resizeObserver = null
let refitTimer = null
onMounted(() => {
  for (const icon of rootEl.value?.querySelectorAll(".vue-flow__controls svg") || []) icon.setAttribute("aria-hidden", "true")
  if (rootEl.value && !keyboard.isOpen.value) props.view.setViewportSize(rootEl.value.clientWidth, rootEl.value.clientHeight)
  if (typeof ResizeObserver === "undefined" || !rootEl.value) return
  resizeObserver = new ResizeObserver(([entry]) => {
    canvasSize.value = { width: entry.contentRect.width, height: entry.contentRect.height }
    measureCorner()
    // What an on-screen keyboard leaves of the canvas is for writing: nothing is arranged for it.
    if (keyboard.isOpen.value) return
    props.view.setViewportSize(entry.contentRect.width, entry.contentRect.height)
    // A canvas that resizes under an untouched fit (toolbar wrap, window resize) is fitted again.
    clearTimeout(refitTimer)
    refitTimer = setTimeout(() => {
      if (lastFit && sameViewport(getViewport(), lastFit)) fit()
    }, 150)
  })
  resizeObserver.observe(rootEl.value)
})
onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  clearTimeout(refitTimer)
})

let lastFit = null
const sameViewport = (a, b) => Math.abs(a.x - b.x) < 1 && Math.abs(a.y - b.y) < 1 && Math.abs(a.zoom - b.zoom) < 0.001

// A drag publishes live positions to the view store, so backdrops and edges follow it
// and a status refresh mid-drag re-renders the node where the pointer has it.
let drag = null
// Where the pointer came down. A drag begins only some way from there, for a finger farther than for a mouse.
let pressed = null

function onPress(event) {
  answered = false
  pressed = { x: event.clientX, y: event.clientY }
}

/** How far the pointer had gone from where it took the node when the drag began, in canvas units. */
function slipOf(event) {
  const at = event?.touches?.[0] || event
  const { zoom } = viewport.value
  return pressed && at ? { x: ownPx(at.clientX - pressed.x) / zoom, y: ownPx(at.clientY - pressed.y) / zoom } : { x: 0, y: 0 }
}

function groupMembers(node) {
  const g = node.data?.group
  return g ? [...g.creatureIds, ...g.channelIds, ...(g.extraIds || [])] : []
}

function onNodeDragStart({ node, event }) {
  const at = new Map(props.nodes.map((n) => [n.id, n.position]))
  const members = node.type === "group" ? groupMembers(node).filter((id) => at.has(id)) : []
  drag = { id: node.id, origin: { ...node.position }, slip: slipOf(event), members: members.map((id) => [id, { ...at.get(id) }]) }
}

function dragTargets(node) {
  if (!drag || drag.id !== node.id) return {}
  const { origin, slip } = drag
  if (!drag.members.length) return node.type === "group" ? {} : { [node.id]: { x: node.position.x + slip.x, y: node.position.y + slip.y } }
  const dx = node.position.x - origin.x + slip.x
  const dy = node.position.y - origin.y + slip.y
  return Object.fromEntries(drag.members.map(([id, p]) => [id, { x: p.x + dx, y: p.y + dy }]))
}

// Where the drag has brought its nodes. Read once per step: Vue Flow then holds the places given here, not its own.
let brought = {}
function onNodeDrag({ node }) {
  brought = dragTargets(node)
  props.view.setDragPositions(brought)
}

function onNodeDragStop() {
  if (Object.keys(brought).length) props.view.rememberPositions(brought)
  brought = {}
  props.view.setDragPositions(null)
  drag = null
}

watch(
  () => props.fitSignal,
  async () => {
    // Fit only after Vue Flow has measured the new nodes, or the bounds are stale.
    await nextTick()
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
    const moved = arrived.value ? fitAround() : arrive()
    // One that was under way before is not the one asked for.
    if (asked?.fits !== props.fitSignal) asked?.answer(moved || placesNow() !== asked.places)
  },
)

// Whether this view has its first picture; what is drawn is shown from then on.
const arrived = ref(false)

/** Show the picture this view was left with, else all; with a chat that is open in it. Nothing moves to get there. */
function arrive() {
  arrived.value = true
  const left = props.picture?.back()
  if (left) {
    lastFit = left.fit
    setViewport(left.viewport)
  } else fit(0)
  const at = left?.viewport || lastFit
  const open = props.nodes.filter((n) => n.data?.open)
  if (at && open.length && !open.some((n) => inPicture(n, at))) void reveal(() => frameOf(open.at(-1)), 0, at, REVEAL_ZOOM, 0)
  return true
}
onBeforeUnmount(() => arrived.value && props.picture?.keep({ viewport: { ...getViewport() }, fit: lastFit }))

/** The opened node somebody works in: that with the focus, else the one opened last. */
function workedIn() {
  const open = new Map(props.nodes.filter((n) => n.data?.open).map((n) => [n.id, n]))
  const id = document.activeElement?.closest?.(".vue-flow__node")?.dataset.id
  return open.get(id) || open.get(Object.keys(props.view.opened).findLast((one) => open.has(one)))
}

/** Bring all into view, with an opened node no smaller than it was, as far as that is needed to read it. */
function fitAround() {
  const before = getViewport().zoom
  const moved = fit()
  const node = workedIn()
  if (moved && node && lastFit) void reveal(() => frameOf(node), 0, lastFit, Math.min(before, REVEAL_ZOOM))
  return moved
}

// An arrangement that takes the node somebody works in out of the picture is followed by it.
watch(
  () => props.nodes,
  (now, before) => {
    const node = arrived.value && !drag && workedIn()
    const was = node && before.find((n) => n.id === node.id)
    const at = getViewport()
    if (was?.data?.open && inPicture(was, at) && !inPicture(node, at)) void reveal(() => frameOf(node), 0, at, Math.min(at.zoom, REVEAL_ZOOM))
  },
)

const frameOf = ({ position, style }) => ({ ...position, width: parseFloat(style.width), height: parseFloat(style.height) })

/** Whether the middle of `node` is on the canvas with the viewport `at`. */
function inPicture(node, at) {
  const { x, y, width, height } = frameOf(node)
  const middle = { x: (x + width / 2) * at.zoom + at.x, y: (y + height / 2) * at.zoom + at.y }
  return middle.x > 0 && middle.y > 0 && middle.x < rootEl.value.clientWidth && middle.y < rootEl.value.clientHeight
}

const placesNow = () => JSON.stringify(props.nodes.map((n) => [n.id, n.position]))
// Who waits for a new arrangement: {answer, places, fits}, the last two as they were before it.
let asked = null

/** Arrange the nodes anew; resolves to false when that left everything as it was. */
function rearrange() {
  asked?.answer(true)
  return new Promise((resolve) => {
    const answer = (changed) => {
      asked = null
      resolve(changed)
    }
    asked = { answer, places: placesNow(), fits: props.fitSignal }
    props.view.relayout()
  })
}

// An arrangement that failed or had no nodes is followed by no fit.
watch(
  () => props.layoutEnds,
  () => asked?.fits === props.fitSignal && asked.answer(true),
)
onBeforeUnmount(() => asked?.answer(true))

/** Bring all into view; false when it is already. Never zooms below legible text: the minimap covers what falls outside. */
function fit(ms = moveFor(200)) {
  const bounds = contentBounds()
  const canvas = rootEl.value && ownRect(rootEl.value.getBoundingClientRect())
  if (!bounds || !canvas?.width) {
    fitView({ padding: FIT_PAD, duration: ms, minZoom: props.fitMinZoom * pageZoom.value, maxZoom: FIT_MAX * pageZoom.value })
    return true
  }
  const mapEl = rootEl.value.querySelector(".vue-flow__minimap")
  const map = mapEl && ownRect(mapEl.getBoundingClientRect())
  lastFit = fitViewport(bounds, { width: canvas.width, height: canvas.height }, map ? { width: map.width, height: map.height, right: canvas.right - map.right, bottom: canvas.bottom - map.bottom } : null, props.fitMinZoom)
  if (sameViewport(getViewport(), lastFit)) return false
  setViewport(lastFit, { duration: ms })
  return true
}

function contentBounds() {
  const list = getNodes.value.filter((n) => n.dimensions?.width)
  if (!list.length) return null
  const x0 = Math.min(...list.map((n) => n.computedPosition.x))
  const y0 = Math.min(...list.map((n) => n.computedPosition.y)) - props.above
  const x1 = Math.max(...list.map((n) => n.computedPosition.x + n.dimensions.width))
  const y1 = Math.max(...list.map((n) => n.computedPosition.y + n.dimensions.height))
  return { x: x0, y: y0, width: x1 - x0, height: y1 - y0 }
}

function targetOf(id) {
  return props.nodes.find((n) => n.id === id)?.data?.target || null
}

function entryOf(id) {
  const target = targetOf(id)
  if (!target) return null
  return { id, kind: target.kind, creature: target.kind === "creature" ? target.item : null, channel: target.kind === "channel" ? target.item : null }
}

function openMenuFor(event, id) {
  const target = targetOf(id)
  if (!target) return
  props.view.select(target.kind, target.selectId || id)
  const anchor = event.type === "click" ? buttonMenuAnchor(event) : contextMenuAnchor(event)
  emit("menu", { ...anchor, target })
}
provide("ktGraphMenu", openMenuFor)
provide(
  "ktGraphZoom",
  computed(() => viewport.value.zoom),
)

// Vue Flow also runs this over every edge it is given; those carry an id and are already valid.
function isValidConnection(conn) {
  if (conn.id) return true
  return !!connectionIntent(entryOf(conn.source), conn.sourceHandle, entryOf(conn.target))
}

let pendingConnect = null

function onConnectStart(params) {
  pendingConnect = { nodeId: params.nodeId, handleId: params.handleId, connected: false }
}

function onConnect(conn) {
  if (pendingConnect) pendingConnect.connected = true
  const source = entryOf(conn.source)
  const target = entryOf(conn.target)
  const intent = connectionIntent(source, conn.sourceHandle, target)
  if (intent) props.actions.connect(intent, source, target)
}

// A drop anywhere on a node body connects to it; a drop on empty canvas opens quick-add.
function onConnectEnd(event) {
  const pending = pendingConnect
  pendingConnect = null
  if (!pending || pending.connected || !event) return
  const point = "changedTouches" in event && event.changedTouches?.length ? event.changedTouches[0] : event
  const source = entryOf(pending.nodeId)
  if (!source) return
  const hit = document
    .elementsFromPoint(point.clientX, point.clientY)
    .map((el) => el.closest?.(".vue-flow__node"))
    .find(Boolean)
  const targetId = hit?.dataset?.id
  if (targetId && targetId !== source.id) {
    const target = entryOf(targetId)
    const intent = connectionIntent(source, pending.handleId, target)
    if (intent) props.actions.connect(intent, source, target)
    return
  }
  if (!hit && source.kind === "creature") {
    emit("quick-add", { clientX: point.clientX, clientY: point.clientY, context: { creatureId: source.id, handle: pending.handleId } })
  }
}

// Vue Flow tells of a press that hardly moved when it ends, and the browser's click can follow:
// always for a finger, which is why its end is passed over, and sometimes for a mouse.
let answered = false

function onNodeClick({ node, event }) {
  if (answered || event.type === "touchend") return
  answered = event.type !== "click"
  const target = node.data?.target
  if (target) props.view.select(target.kind, target.selectId || node.id)
  rootEl.value?.focus({ preventScroll: true })
  if (target?.kind === "group") emit("show-card", pointOf(event))
  // The second click of a double click does not close what the first one opened.
  else if (event.detail < 2 && opensAt(event.target)) emit("open-chat", node.id)
}

const opensAt = (el) => !!el?.closest?.(".kt-graph-head") && !el.closest(".vue-flow__handle")

function onPaneClick() {
  props.view.select(null)
  emit("pane-click")
}

function onNodeDoubleClick({ node }) {
  if (node.data?.target?.kind === "group") props.view.toggleCollapse(node.id)
}

function onNodeContextMenu({ event, node }) {
  event.preventDefault()
  openMenuFor(event, node.id)
}

const pointOf = (event) => screenToFlowCoordinate({ x: event.clientX, y: event.clientY })

const linesUnder = ({ clientX, clientY }) => [...new Set(document.elementsFromPoint(clientX, clientY).map((el) => el.closest(".vue-flow__edge")))].filter((el) => el && rootEl.value.contains(el))

/** Take the line at the place of `event`, as a click on it does; false when none is there. */
function takeLine(event) {
  const [top] = linesUnder(event)
  const edge = top && props.edges.find((e) => e.id === top.dataset.id)
  if (edge) onEdgeClick({ event, edge })
  return !!edge
}

/** The line meant at the place of `event`, where Vue Flow gives the one on top; a click takes the next of those on each other. */
function lineAt({ edge, event }, step = 1) {
  const paths = new Map(linesUnder(event).map((el) => [el.dataset.id, el.querySelector(".vue-flow__edge-path").getAttribute("d")]))
  if (paths.size < 2) return edge
  const lines = props.edges.filter((e) => paths.has(e.id)).map((e) => ({ id: e.id, path: paths.get(e.id) }))
  const id = lineNear(lines.reverse(), pointOf(event), props.view.selection?.id, step)
  return props.edges.find((e) => e.id === id)
}

let pointedNode = null
function point(id) {
  pointedNode = id
  emit("hover", id)
}
// A node that goes away under the pointer sends no leave.
watch(
  () => props.nodes,
  (nodes) => pointedNode && !nodes.some((n) => n.id === pointedNode) && point(null),
)

// The line under the pointer, and where on the canvas the pointer is.
const pointed = shallowRef(null)
function onEdgePoint(at) {
  pointed.value = at && { id: lineAt(at).id, point: pointOf(at.event) }
  emit("hover-edge", pointed.value && pointed.value.id)
}
const words = computed(() => {
  const line = pointed.value
  if (!line || Object.keys(props.view.dragPositions).length || !props.edges.some((e) => e.id === line.id)) return []
  return props.lineWords(line.id)
})

function onEdgeClick({ event, edge: top }) {
  const edge = lineAt({ event, edge: top })
  if (edge.data?.target) props.view.select("edge", edge.id, edge.data.target.item)
  rootEl.value?.focus({ preventScroll: true })
  if (edge.data?.target) emit("show-card", pointOf(event))
}

function onEdgeContextMenu({ event, edge: top }) {
  event.preventDefault()
  const edge = lineAt({ event, edge: top }, 0)
  if (!edge.data?.target) return
  props.view.select("edge", edge.id, edge.data.target.item)
  const item = props.view.selected?.item || edge.data.target.item
  emit("menu", { x: event.clientX, y: event.clientY, target: { kind: "edge", item } })
}

function onPaneContextMenu(event) {
  event.preventDefault()
  const bounds = rootEl.value?.getBoundingClientRect()
  const flowPos = bounds ? project({ x: event.clientX - bounds.left, y: event.clientY - bounds.top }) : null
  emit("menu", { x: event.clientX, y: event.clientY, target: { kind: "pane", flowPos } })
}

function onKeydown(e) {
  if (["INPUT", "TEXTAREA"].includes(e.target?.tagName) || e.target?.closest?.(".kt-graph-opened, .kt-graph-card")) return
  if (onKey(e)) return
  switch (e.key) {
    case "Delete":
    case "Backspace":
      if (props.view.selection) {
        e.preventDefault()
        emit("request-delete")
      }
      break
    case "Escape":
      if (props.view.selection) e.preventDefault()
      props.view.select(null)
      break
    case "f":
      emit("fit")
      break
    case "/":
      e.preventDefault()
      emit("focus-search")
      break
  }
}

const MINIMAP_STATUS = { busy: GEM.aquamarine.main, idle: GEM.aquamarine.light, asks: GEM.amber.main, outage: GEM.amber.main, paused: GEM.amber.main, stopped: "#C5BFB7", away: "#C5BFB7", error: GEM.coral.main }

function minimapColor(node) {
  const target = node.data?.target
  if (node.type === "group") return "transparent"
  if (target?.kind === "channel") return GEM.aquamarine.main
  if (target?.kind === "creature") return MINIMAP_STATUS[shownStatus(target.item)] || GEM.aquamarine.light
  return "#C5BFB7"
}

const REVEAL_PAD = 24
const REVEAL_ZOOM = 0.85

/** Bring the box `boxOf()` gives into view, large enough to read, with the smallest move; up to `beside` more at its sides where it fits. `now` is the viewport it moves from, `legible` the smallest zoom to read it at. */
async function reveal(boxOf, beside = 0, now = getViewport(), legible = REVEAL_ZOOM, ms = moveFor(200)) {
  await nextTick()
  const box = boxOf()
  const canvas = rootEl.value && ownRect(rootEl.value.getBoundingClientRect())
  if (!box || !canvas?.width) return
  const room = Math.min((canvas.width - 2 * REVEAL_PAD) / box.width, (canvas.height - 2 * REVEAL_PAD) / box.height)
  const zoom = Math.max(0.5, Math.min(Math.max(now.zoom, legible), room))
  const along = (start, span, offset, size) => {
    // Growing around the box's own middle keeps it where the eye is.
    const at = start * now.zoom + offset + (span * (now.zoom - zoom)) / 2
    return Math.max(REVEAL_PAD, Math.min(at, size - REVEAL_PAD - span * zoom)) - start * zoom
  }
  const more = Math.max(0, Math.min(beside, ((canvas.width - 2 * REVEAL_PAD) / zoom - box.width) / 2))
  return setViewport({ x: along(box.x - more, box.width + 2 * more, now.x, canvas.width), y: along(box.y, box.height, now.y, canvas.height), zoom }, { duration: ms })
}

const size = () => ({ width: rootEl.value?.clientWidth || 0, height: rootEl.value?.clientHeight || 0 })

/** The largest box `reveal` shows whole and large enough to read. */
function readableRoom() {
  const { width, height } = size()
  return { width: (width - 2 * REVEAL_PAD) / REVEAL_ZOOM, height: (height - 2 * REVEAL_PAD) / REVEAL_ZOOM }
}

/** Place of a canvas point inside this element (px). */
const placeOf = ({ x, y }) => ({ x: x * viewport.value.zoom + viewport.value.x, y: y * viewport.value.zoom + viewport.value.y })

const WORDS_OFF = 16
const WORDS_ROOM = { width: 260, height: 90 }
const FINGER_OFF = 36
/** Beside a canvas point, on the side with room; above a finger, which would cover it. */
function beside(point, finger = false) {
  const at = placeOf(point)
  const { width, height } = size()
  const left = at.x > width - WORDS_ROOM.width && at.x > width / 2
  const above = finger || at.y > height - WORDS_ROOM.height
  return {
    ...(left ? { right: `${width - at.x + WORDS_OFF}px` } : { left: `${at.x + WORDS_OFF}px` }),
    ...(above ? { bottom: `${height - at.y + (finger ? FINGER_OFF : WORDS_OFF)}px` } : { top: `${at.y + WORDS_OFF}px` }),
  }
}

const anyOpen = computed(() => props.nodes.some((n) => props.view.opened[n.id]))

/** Whether an opened node lies under the zoom buttons, which then make way for it. */
const covered = computed(() =>
  props.nodes.some((n) => {
    if (!props.view.opened[n.id]) return false
    const { zoom } = viewport.value
    const at = placeOf(n.position)
    const [right, bottom] = [at.x + parseFloat(n.style.width) * zoom, at.y + parseFloat(n.style.height) * zoom]
    return at.x < zoomCorner.value.width && right > 0 && bottom > canvasSize.value.height - zoomCorner.value.height && at.y < canvasSize.value.height
  }),
)

/** The middle of the canvas, as a point of the window. */
function middle() {
  const { x, y, width, height } = rootEl.value.getBoundingClientRect()
  return { x: x + width / 2, y: y + height / 2 }
}

defineExpose({ fit, rearrange, reveal, takeLine, readableRoom, middle, beside, placeOf, toFlow: screenToFlowCoordinate, zoom: () => getViewport().zoom })
</script>
