<template>
  <FlowHost ref="host" :flow-id="flowId" :view="view" :actions="actions" :nodes="nodes" :edges="edges" :node-types="nodeTypes" :fit-signal="fitSignal" :layout-error="layoutError" :in-place="inPlace" @hover="hoverId = $event" @hover-edge="onHoverEdge" @menu="$emit('menu', $event)" @open-chat="onOpen" @pane-click="pull.cancel()" @show-card="showCard" @request-delete="$emit('request-delete')" @quick-add="$emit('quick-add', $event)" @focus-search="$emit('focus-search')">
    <template #zoom>
      <svg v-if="pulled" class="kt-graph-pull" aria-hidden="true"><path class="vue-flow__connection-path" :d="pulled" fill="none" /></svg>
    </template>
    <div v-if="pullWords.length" class="kt-graph-pull-words" role="status" :style="pullWordsAt" data-test="graph-pull-words">
      <span v-for="line in pullWords" :key="line">{{ line }}</span>
    </div>
    <div v-else-if="edgeWords.length" class="kt-graph-pull-words kt-graph-line-words" aria-hidden="true" :style="edgeWordsAt" data-test="graph-line-words">
      <span v-for="line in edgeWords" :key="line">{{ line }}</span>
    </div>
    <PlaceCard v-if="card && (subject || card.request)" :view="view" :actions="actions" :at="cardAt" :subject="subject" :request="card.request" @ask="ask" @close="closeCard" @went="goTo" />
  </FlowHost>
</template>

<script setup>
import { computed, markRaw, provide, ref, shallowRef } from "vue"

import AggregateNode from "@/features/graph/canvas/nodes/AggregateNode.vue"
import ChannelNode from "@/features/graph/canvas/nodes/ChannelNode.vue"
import CreatureNode from "@/features/graph/canvas/nodes/CreatureNode.vue"
import GroupNode from "@/features/graph/canvas/nodes/GroupNode.vue"
import PlaceCard from "@/features/graph/canvas/opened/PlaceCard.vue"
import { usePlaceCard } from "@/features/graph/canvas/opened/usePlaceCard"
import { usePortPull } from "@/features/graph/canvas/ports/usePortPull"
import FlowHost from "@/features/graph/views/shared/FlowHost.vue"
import { backdropElements, edgeElement } from "@/features/graph/views/shared/elements"
import { groupTitle } from "@/features/graph/graphTheme"
import { useViewLayout } from "@/features/graph/live/useViewLayout"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { layoutGraph } from "@/features/graph/model/layout/auto"
import { controlDock } from "@/features/graph/model/layout/place/dock"
import { sizeOf } from "@/features/graph/model/layout/place/elk"
import { closedPlace, withRoom } from "@/features/graph/model/layout/place/room"
import { hoverNeighbourhood } from "@/features/graph/model/layout/route/edges"
import { curvedPath, straightPath } from "@/features/graph/model/layout/route/lines"
import { directionOf, portRoute, portRoutes, throughPorts } from "@/features/graph/model/layout/route/ports"
import { orthogonalRoute, roundedPath } from "@/features/graph/model/layout/route/route"
import { joinOf, joinedSessions } from "@/features/graph/model/join"
import { lineWords } from "@/features/graph/model/line"
import { PORTS, portPoint, withPorts } from "@/features/graph/model/ports"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
  flowId: { type: String, required: true },
  // Chat and details open on the canvas; otherwise the page shows them beside it.
  inPlace: { type: Boolean, default: true },
})
const emit = defineEmits(["request-delete", "quick-add", "open-chat", "focus-search", "menu"])

const { t } = useI18n()
const live = useGraphLiveStore()
const host = ref(null)
const hoverId = ref(null)
const hoverEdgeId = ref(null)

const nodeTypes = {
  creature: markRaw(CreatureNode),
  channel: markRaw(ChannelNode),
  group: markRaw(GroupNode),
  aggregate: markRaw(AggregateNode),
}

const projection = computed(() => props.view.projection)

// Nodes that come or go are laid out anew; a connection made or cut leaves all where they are.
const placement = computed(() => {
  const p = projection.value
  return `${p.groupBy}|${p.nodes.map((n) => `${n.id}@${n.parent || ""}`).join(",")}|${props.view.layoutNonce}`
})
const structure = computed(
  () =>
    `${placement.value}|${projection.value.edges
      .filter((e) => e.kind !== "lineage")
      .map((e) => e.id)
      .join(",")}`,
)
const fitScope = computed(() => `${props.view.effectiveSessionId || "*"}|${projection.value.groupBy}|${props.view.layoutNonce}|${props.view.sample || ""}`)

const {
  boxes: closedBoxes,
  routes,
  chosen,
  layoutError,
  fitSignal,
} = useViewLayout({
  view: props.view,
  input: projection,
  structure,
  placement,
  run: async (p, ctx) => throughPorts(p, await layoutGraph({ ...p, dock: controlDock(p), ports: true }, "network", ctx), ctx),
  sizeOf,
  fitScope,
})

// Inputs and outputs lie on the edges the layout runs along; the lines join them.
const direction = computed(() => directionOf(chosen.value))
const lines = computed(() => withPorts(projection.value, closedBoxes.value, direction.value))

// An opened node is larger than its place; the others make room.
const places = computed(() => [...closedBoxes.value].map(([id, box]) => ({ id, ...box, open: props.view.opened[id] || null })))
const heldId = computed(() => Object.keys(props.view.dragPositions)[0] || null)
const boxes = computed(() => withRoom(places.value, heldId.value))

const hoverLit = computed(() => (hoverId.value && !pull.state.from ? hoverNeighbourhood(hoverId.value, projection.value) : null))
const multiHost = computed(() => projection.value.stats.hosts > 1 && projection.value.groupBy !== "host")

function isDim(id) {
  if (projection.value.dimmed.has(id)) return true
  return !!hoverLit.value && !hoverLit.value.has(id)
}

function isLit(id) {
  if (hoveredEdge.value && !pull.state.from && (hoveredEdge.value.source === id || hoveredEdge.value.target === id)) return true
  return !!hoverLit.value && hoverLit.value.has(id) && hoverId.value !== id
}

const groupStatuses = computed(() => {
  const map = new Map()
  for (const g of projection.value.groups)
    map.set(
      g.id,
      g.creatureIds.map((id) => props.view.index.get(id)?.item?.status || "idle"),
    )
  return map
})

// The two ports of the line under the pointer, or of the one whose card is shown.
const litPorts = computed(() => {
  const line = lines.value.find((e) => e.id === (hoverEdgeId.value || card.value?.id))
  return new Map((line?.ends || []).map((end) => [end.id, end.port]))
})

const nodes = computed(() => {
  const p = projection.value
  const out = backdropElements(p.groups, boxes.value, props.view)
  for (const n of p.nodes) {
    const box = boxes.value.get(n.id)
    if (!box) continue
    const node = {
      id: n.id,
      type: n.kind,
      position: { x: box.x, y: box.y },
      style: { width: `${box.width}px`, height: `${box.height}px` },
      selected: props.view.selection?.id === n.id,
      connectable: false,
      zIndex: props.view.opened[n.id] ? 5 : 1,
    }
    const common = { dimmed: isDim(n.id), lit: isLit(n.id), litPort: litPorts.value.get(n.id), open: !!props.view.opened[n.id], direction: direction.value }
    if (n.kind === "creature") {
      node.data = { ...common, target: { kind: "creature", item: n.creature }, creature: n.creature, showHost: multiHost.value }
    } else if (n.kind === "channel") {
      node.data = { ...common, target: { kind: "channel", item: n.channel }, channel: n.channel, lastMessage: live.lastMessages[n.id] || null, pulseAt: live.pulses[n.id] || 0 }
    } else {
      node.data = { ...common, target: { kind: "group", item: n.group }, group: n.group, memberStatuses: groupStatuses.value.get(n.id) || [], onToggleCollapse: props.view.toggleCollapse }
    }
    out.push(node)
  }
  return out
})

// A route laid out with the nodes holds while its two ends lie where they were and nothing lies on it.
// While a node is dragged only the lines it touches are led anew.
const ways = computed((before) => {
  if (props.view.edgeStyle !== "orthogonal") return new Map()
  const quick = !!heldId.value && !!before?.size
  return portRoutes(lines.value, boxes.value, quick ? before : routes.value, direction.value, { quick, groups: projection.value.groups })
})

const edges = computed(() =>
  lines.value
    // Vue Flow drops edges whose endpoints are not nodes yet, so only placed endpoints are passed.
    .filter((e) => boxes.value.has(e.source) && boxes.value.has(e.target))
    .map((e) => {
      const [source, target] = e.ends ? e.ends.map((end) => end.id) : [e.source, e.target]
      return edgeElement(e, {
        source,
        target,
        ports: e.ends?.map((end) => portPoint(boxes.value.get(end.id), end, direction.value)),
        points: e.ends || props.view.edgeStyle !== "orthogonal" ? ways.value.get(e.id) : orthogonalRoute(boxes.value.get(source), boxes.value.get(target)),
        line: props.view.edgeStyle,
        direction: direction.value,
        selected: props.view.selection?.id === e.id,
        dimmed: isDim(e.id),
        lit: hoverEdgeId.value === e.id || (!!hoverLit.value && hoverLit.value.has(e.id)),
        told: hoverEdgeId.value === e.id,
        pulseAt: e.kind === "channel" ? live.pulses[e.target] || 0 : 0,
      })
    }),
)

// ── pulling a line ──────────────────────────────────────────────────

const nodeById = computed(() => new Map(projection.value.nodes.map((n) => [n.id, n])))

function pullNode(id) {
  const n = nodeById.value.get(id)
  return n?.creature || n?.channel ? { id, kind: n.kind, creature: n.creature || null, channel: n.channel || null } : null
}

// What a line dropped on the empty canvas makes there.
const NEW_AT = { say: "send", give: "wire" }

const pull = usePortPull({
  nodeOf: pullNode,
  boxes,
  direction,
  edges: computed(() => props.view.model.edges),
  flowPoint: (e) => host.value.toFlow({ x: e.clientX, y: e.clientY }),
  zoom: () => host.value.zoom(),
  act: {
    allowed: () => !props.view.isSample,
    waits: props.actions.endWaits,
    join: ({ intent, source, target }) => props.actions.connect(intent, source, target),
    empty: ({ node, port }) => {
      if (NEW_AT[port]) emit("quick-add", { context: { creatureId: node.id, handle: NEW_AT[port] } })
    },
  },
})
provide("ktPortPull", pull)

const middleOf = ({ node, port }) => portPoint(boxes.value.get(node.id), { kind: node.kind, port }, direction.value)

/** The line being pulled, in the shape it will have. */
const pulled = computed(() => {
  const { from, to, point } = pull.state
  const free = to ? middleOf(to) : point
  if (!from || !free) return ""
  const outward = PORTS[from.node.kind][from.port].out
  const [a, b] = outward ? [middleOf(from), free] : [free, middleOf(from)]
  if (props.view.edgeStyle === "straight") return straightPath(a, b).path
  if (props.view.edgeStyle === "curved") return curvedPath(a, b, direction.value).path
  return roundedPath(portRoute(a, b, direction.value, to ? [...boxes.value.values()] : []))
})

const sessionName = (id) => props.view.model.sessions.find((s) => s.id === id)?.name || id

/** What letting go does, said before. */
const pullWords = computed(() => {
  const { from, to, armed, bare, waits } = pull.state
  if (!from) return []
  if (waits) return [waits]
  if (to) {
    const join = joinOf(from, to)
    const { intent, source, target } = join
    const joined = joinedSessions(join)
    const words = [t(`graph.join.${intent}`, { source: (source.creature || source.channel).name, target: (target.creature || target.channel).name })]
    if (joined) words.push(t("graph.join.sessions", { a: sessionName(joined[0]), b: sessionName(joined[1]) }))
    return words
  }
  if (armed) return [t("graph.join.pick")]
  if (!bare || !NEW_AT[from.port]) return []
  return [t(`graph.join.new.${from.port}`, { name: from.node.creature.name })]
})
const WORDS_OFF = 16
const WORDS_ROOM = { width: 260, height: 90 }
const FINGER_OFF = 36
/** Beside a point, on the side with room; above a finger, which would cover them. */
const besidePoint = (point, finger = false) => {
  const at = host.value.placeOf(point)
  const { width, height } = host.value.size()
  const left = at.x > width - WORDS_ROOM.width && at.x > width / 2
  const above = finger || at.y > height - WORDS_ROOM.height
  return {
    ...(left ? { right: `${width - at.x + WORDS_OFF}px` } : { left: `${at.x + WORDS_OFF}px` }),
    ...(above ? { bottom: `${height - at.y + (finger ? FINGER_OFF : WORDS_OFF)}px` } : { top: `${at.y + WORDS_OFF}px` }),
  }
}
const pullWordsAt = computed(() => {
  const { from, to, point, finger } = pull.state
  return from && besidePoint(point || middleOf(to || from), finger)
})

// ── the line under the pointer ──────────────────────────────────────

const hoverPoint = shallowRef(null)
function onHoverEdge(id, point = null) {
  hoverEdgeId.value = id
  hoverPoint.value = point
}
const hoveredEdge = computed(() => (hoverEdgeId.value && projection.value.edges.find((e) => e.id === hoverEdgeId.value)) || null)
const itemOf = (id) => props.view.index.get(id)?.item
const nameOf = (id) => itemOf(id)?.name || groupName(id)
function groupName(id) {
  const group = projection.value.groups.find((g) => g.id === id)
  return group ? groupTitle(group, t) : id
}
const edgeWords = computed(() => {
  const edge = hoveredEdge.value
  if (!edge || !hoverPoint.value || pull.state.from || heldId.value || card.value?.id === edge.id) return []
  return lineWords(edge, { nameOf, itemOf, t })
})
const edgeWordsAt = computed(() => hoverPoint.value && besidePoint(hoverPoint.value))

// ── the card of a line, a group or a question ───────────────────────

const { card, subject, show, close: closeCard, ask } = usePlaceCard(props.view)
const cardAt = computed(() => host.value.placeOf(card.value.at))

/** Canvas point a card without a click belongs to: the line's middle or the node's corner. */
function anchorOf(id) {
  const ends = edges.value.find((e) => e.id === id)?.data.ports
  if (ends) return { x: (ends[0].x + ends[1].x) / 2, y: (ends[0].y + ends[1].y) / 2 }
  const node = nodes.value.find((n) => n.id === id)
  return node ? { ...node.position } : { x: 0, y: 0 }
}

function showCard(at = null, { id = props.view.selection?.id, request = null } = {}) {
  show(at || anchorOf(id), { id, request })
}

/** The card led to another node: bring it into view. */
function goTo(id) {
  if (boxes.value.has(id)) void host.value.reveal(() => boxes.value.get(id))
}

// ── opening a node ──────────────────────────────────────────────────

/** Open a creature or channel where it is, on the tab `tab`. */
function openNode(id = props.view.selection?.id, tab = "chat") {
  const kind = nodeById.value.get(id)?.kind
  if (kind !== "creature" && kind !== "channel") return false
  props.view.openNode(id, kind, tab, host.value.readableRoom())
  void host.value.reveal(() => boxes.value.get(id))
  return true
}

function onOpen(id = props.view.selection?.id) {
  if (!props.inPlace) emit("open-chat")
  else if (boxes.value.has(id) && nodeById.value.get(id)?.kind !== "aggregate") toggleNode(id)
  else if (id) showCard()
}

function toggleNode(id) {
  if (props.view.opened[id]) props.view.closeNode(id)
  else openNode(id)
}

props.view.setPlacing((positions) => {
  const [[id, at]] = Object.entries(positions)
  return Object.keys(positions).length === 1 ? { [id]: closedPlace(places.value, id, at) } : positions
})

/** The card at a point of the window; a question alone has no `id`. */
function cardAtWindow(at, what) {
  showCard(at && host.value.toFlow(at), { id: null, ...what })
}

defineExpose({ fit: () => host.value?.fit(), openNode, showCard: cardAtWindow })
</script>
