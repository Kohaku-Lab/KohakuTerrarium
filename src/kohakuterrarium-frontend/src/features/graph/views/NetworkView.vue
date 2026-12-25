<template>
  <FlowHost ref="host" :flow-id="flowId" :view="view" :actions="actions" :nodes="nodes" :edges="edges" :node-types="nodeTypes" :fit-signal="fitSignal" :above="above" :picture="picture" :layout-ends="layoutEnds" :layout-error="layoutError" :arranging="projection.nodes.length > 0" :elevate="false" :line-words="wordsOf" @fit="$emit('fit')" @pinch="pull.drop()" @hover="hoverId = $event" @hover-edge="hoverEdgeId = $event" @menu="$emit('menu', $event)" @open-chat="onOpen" @pane-click="pull.cancel()" @show-card="showCard" @request-delete="$emit('request-delete')" @quick-add="$emit('quick-add', $event)" @focus-search="$emit('focus-search')">
    <template #zoom>
      <svg v-if="pulled" class="kt-graph-pull" aria-hidden="true"><path class="vue-flow__connection-path" :d="pulled" fill="none" /></svg>
    </template>
    <div v-if="pullWords.length" class="kt-graph-pull-words" role="status" :style="pullWordsAt" data-test="graph-pull-words">
      <span v-for="line in pullWords" :key="line">{{ line }}</span>
    </div>
    <PlaceCard v-if="card && (subject || card.request)" :view="view" :actions="actions" :at="cardAt" :subject="subject" :request="card.request" @ask="ask" @close="closeCard" @went="goTo" />
  </FlowHost>
</template>

<script setup>
import { computed, markRaw, provide, ref, watch } from "vue"

import AggregateNode from "@/features/graph/canvas/nodes/AggregateNode.vue"
import ChannelNode from "@/features/graph/canvas/nodes/ChannelNode.vue"
import CreatureNode from "@/features/graph/canvas/nodes/CreatureNode.vue"
import GroupNode from "@/features/graph/canvas/nodes/GroupNode.vue"
import PlaceCard from "@/features/graph/canvas/opened/PlaceCard.vue"
import { useInPlace } from "@/features/graph/canvas/opened/useInPlace"
import { usePortPull } from "@/features/graph/canvas/ports/usePortPull"
import FlowHost from "@/features/graph/views/shared/FlowHost.vue"
import { backdropElements, edgeElement, kindsOnce } from "@/features/graph/views/shared/elements"
import { groupTitle } from "@/features/graph/graphTheme"
import { shownStatus } from "@/state/sessions/members/creatureStatus"
import { useLines } from "@/features/graph/live/useLines"
import { useViewLayout } from "@/features/graph/live/useViewLayout"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { layoutGraph } from "@/features/graph/model/layout/auto"
import { controlDock } from "@/features/graph/model/layout/place/dock"
import { sizeOf } from "@/features/graph/model/layout/place/elk"
import { creaturesOf, withFigures } from "@/features/graph/model/layout/place/figures"
import { hoverNeighbourhood } from "@/features/graph/model/layout/route/edges"
import { directionOf, throughPorts, withHeadroom } from "@/features/graph/model/layout/route/ports"
import { joinOf, joinedSessions } from "@/features/graph/model/join"
import { lineWords } from "@/features/graph/model/line"
import { PORTS, portPoint } from "@/features/graph/model/ports"
import { looksShown } from "@/features/looks/store/shown"
import { did } from "@/features/pointing/pointing"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
  flowId: { type: String, required: true },
})
const emit = defineEmits(["fit", "request-delete", "quick-add", "focus-search", "menu"])

const { t } = useI18n()
const live = useGraphLiveStore()
const host = ref(null)
const hoverId = ref(null)
const hoverEdgeId = ref(null)
// What was moved last. It lies over a node it was dropped on, whose ports would else take its taps.
const movedLast = ref([])
watch(
  () => props.view.dragPositions,
  (places) => {
    const ids = Object.keys(places)
    if (ids.length && ids.join() !== movedLast.value.join()) movedLast.value = ids
  },
)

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
  return `${p.groupBy}|${p.nodes.map((n) => `${n.id}@${n.parent || ""}`).join(",")}|${props.view.layoutNonce}|${looksShown.value}`
})
const structure = computed(
  () =>
    `${placement.value}|${projection.value.edges
      .filter((e) => e.kind !== "lineage")
      .map((e) => e.id)
      .join(",")}`,
)
const fitScope = computed(() => `${props.view.effectiveSessionId || "*"}|${projection.value.groupBy}|${props.view.layoutNonce}|${props.view.sample || ""}|${looksShown.value}`)

const {
  boxes: closedBoxes,
  routes,
  chosen,
  layoutError,
  fitSignal,
  above,
  layoutEnds,
  picture,
} = useViewLayout({
  view: props.view,
  input: projection,
  structure,
  placement,
  run: async (p, ctx) => {
    const placed = { ...p, dock: controlDock(p), ports: true }
    const laid = await layoutGraph(placed, "network", ctx)
    return throughPorts(placed, looksShown.value ? withFigures(laid, placed, creaturesOf(p), props.view.viewportSize) : laid, ctx)
  },
  sizeOf,
  fitScope,
})

const groups = computed(() => withHeadroom(projection.value.groups, directionOf(chosen.value)))

const nodeById = computed(() => new Map(projection.value.nodes.map((n) => [n.id, n])))
const kindOf = (id) => {
  const kind = nodeById.value.get(id)?.kind
  return kind === "creature" || kind === "channel" ? kind : null
}
const { boxes, heldId, card, subject, cardAt, closeCard, ask, showCard, goTo, onOpen, exposed } = useInPlace({
  view: props.view,
  host,
  closed: closedBoxes,
  kindOf,
  lines: () => projection.value.edges,
  drawn: () => ({ nodes: nodes.value, edges: edges.value }),
})

// Inputs and outputs lie on the edges the layout runs along; the lines join them.
const { direction, lines, drawnBy, pathBetween } = useLines({
  view: props.view,
  drawing: computed(() => ({ ...projection.value, groups: groups.value })),
  closed: closedBoxes,
  boxes,
  heldId,
  routes,
  chosen,
})

const hoverLit = computed(() => (hoverId.value && !props.view.opened[hoverId.value] && !pull.state.from ? hoverNeighbourhood(hoverId.value, projection.value) : null))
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
      g.creatureIds.map((id) => shownStatus(props.view.index.get(id)?.item || { status: "idle" })),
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
  const out = backdropElements(groups.value, boxes.value, props.view)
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
      zIndex: props.view.opened[n.id] ? 5 : movedLast.value.includes(n.id) ? 2 : 1,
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

const edges = computed(() =>
  kindsOnce(
    lines.value
      // Vue Flow drops edges whose endpoints are not nodes yet, so only placed endpoints are passed.
      .filter((e) => boxes.value.has(e.source) && boxes.value.has(e.target))
      .map((e) =>
        edgeElement(e, {
          ...drawnBy(e),
          selected: props.view.selection?.id === e.id,
          dimmed: isDim(e.id),
          lit: hoverEdgeId.value === e.id || (!!hoverLit.value && hoverLit.value.has(e.id)),
          told: hoverEdgeId.value === e.id,
          pulseAt: e.kind === "channel" ? live.pulses[e.target] || 0 : 0,
        }),
      ),
  ),
)

// ── pulling a line ──────────────────────────────────────────────────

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
    line: (e) => host.value.takeLine(e),
    waits: props.actions.endWaits,
    join: async ({ intent, source, target }) => {
      if (await props.actions.connect(intent, source, target)) did("graph.port:")
    },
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
  return pathBetween(a, b, to ? [...boxes.value.values()] : [])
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
const pullWordsAt = computed(() => {
  const { from, to, point, finger } = pull.state
  return from && host.value.beside(point || middleOf(to || from), finger)
})

// ── the line under the pointer ──────────────────────────────────────

const hoveredEdge = computed(() => (hoverEdgeId.value && projection.value.edges.find((e) => e.id === hoverEdgeId.value)) || null)
const itemOf = (id) => props.view.index.get(id)?.item
const nameOf = (id) => itemOf(id)?.name || groupName(id)
function groupName(id) {
  const group = projection.value.groups.find((g) => g.id === id)
  return group ? groupTitle(group, t) : id
}
function wordsOf(id) {
  const edge = projection.value.edges.find((e) => e.id === id)
  if (!edge || pull.state.from || card.value?.id === id) return []
  return lineWords(edge, { nameOf, itemOf, t })
}

defineExpose(exposed)
</script>
