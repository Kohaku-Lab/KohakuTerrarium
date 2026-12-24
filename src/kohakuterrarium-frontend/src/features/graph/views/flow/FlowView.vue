<template>
  <FlowHost ref="host" :flow-id="flowId" :view="view" :actions="actions" :nodes="nodes" :edges="edges" :node-types="nodeTypes" :fit-signal="fitSignal" :layout-error="layoutError" :line-words="wordsOf" connectable :fit-min-zoom="0.85" @hover="hoverId = $event" @menu="$emit('menu', $event)" @open-chat="onOpen" @show-card="showCard" @request-delete="$emit('request-delete')" @quick-add="$emit('quick-add', $event)" @focus-search="$emit('focus-search')">
    <PlaceCard v-if="card && (subject || card.request)" :view="view" :actions="actions" :at="cardAt" :subject="subject" :request="card.request" @ask="ask" @close="closeCard" @went="goTo" />
  </FlowHost>
</template>

<script setup>
import { computed, markRaw, ref } from "vue"

import AggregateNode from "@/features/graph/canvas/nodes/AggregateNode.vue"
import GroupNode from "@/features/graph/canvas/nodes/GroupNode.vue"
import PlaceCard from "@/features/graph/canvas/opened/PlaceCard.vue"
import { useInPlace } from "@/features/graph/canvas/opened/useInPlace"
import FlowBundleLabel from "@/features/graph/views/flow/FlowBundleLabel.vue"
import FlowHubNode from "@/features/graph/views/flow/FlowHubNode.vue"
import FlowPrivilegedNode from "@/features/graph/views/flow/FlowPrivilegedNode.vue"
import FlowStageNode from "@/features/graph/views/flow/FlowStageNode.vue"
import FlowHost from "@/features/graph/views/shared/FlowHost.vue"
import { backdropElements, edgeElement } from "@/features/graph/views/shared/elements"
import { useViewLayout } from "@/features/graph/live/useViewLayout"
import { groupTitle } from "@/features/graph/graphTheme"
import { neighbourhoodOf } from "@/features/graph/model/data/projection"
import { layoutGraph } from "@/features/graph/model/layout/auto"
import { flowEndpoints, labelSize, sizeOf } from "@/features/graph/model/layout/place/elk"
import { sharedShift, stretched } from "@/features/graph/model/layout/place/room"
import { orthogonalRoute, sideRoute } from "@/features/graph/model/layout/route/route"
import { lineWords } from "@/features/graph/model/line"
import { buildFlowInput, flowLabel } from "@/features/graph/model/views/flow"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
  flowId: { type: String, required: true },
})
defineEmits(["request-delete", "quick-add", "focus-search", "menu"])

const { t } = useI18n()
const host = ref(null)
const hoverId = ref(null)

const nodeTypes = {
  stage: markRaw(FlowStageNode),
  privileged: markRaw(FlowPrivilegedNode),
  hub: markRaw(FlowHubNode),
  group: markRaw(GroupNode),
  aggregate: markRaw(AggregateNode),
  bundleLabel: markRaw(FlowBundleLabel),
}

const input = computed(() => buildFlowInput(props.view.projection, { privilegedLinks: props.view.privilegedLinks }))
const structure = computed(() => {
  const i = input.value
  return `${props.view.projection.groupBy}|${i.nodes.map((n) => `${n.id}@${n.parent || ""}:${n.size ? `${n.size.width}x${n.size.height}` : ""}`).join(",")}|${i.edges
    .filter((e) => !e.side)
    .map((e) => `${e.id}:${e.layoutLabel || ""}`)
    .join(",")}|${i.bundles.map((b) => `${b.id}:${b.text}`).join(",")}|${props.view.layoutNonce}`
})
const fitScope = computed(() => `${props.view.effectiveSessionId || "*"}|${props.view.projection.groupBy}|${props.view.layoutNonce}|${props.view.sample || ""}|${props.view.privilegedLinks}`)

const {
  boxes: closedBoxes,
  routes,
  labels,
  layoutError,
  fitSignal,
} = useViewLayout({
  view: props.view,
  input,
  structure,
  run: (i, ctx) => layoutGraph(i, "flow", ctx),
  sizeOf,
  fitScope,
})

const nodeById = computed(() => new Map(input.value.nodes.map((n) => [n.id, n])))
const { boxes, card, subject, cardAt, closeCard, ask, showCard, goTo, onOpen, exposed } = useInPlace({
  view: props.view,
  host,
  closed: closedBoxes,
  kindOf: (id) => (nodeById.value.get(id)?.creature ? "creature" : null),
  lines: () => input.value.edges,
  drawn: () => ({ nodes: nodes.value, edges: edges.value }),
})
const endBoxes = (...ids) => ids.map((id) => [closedBoxes.value.get(id), boxes.value.get(id)])

const backdrops = computed(() => backdropElements(input.value.groups, boxes.value, props.view))

const hoverLit = computed(() => (hoverId.value ? neighbourhoodOf(hoverId.value, input.value.nodes, input.value.edges) : null))

function isDim(id) {
  if (props.view.projection.dimmed.has(id)) return true
  return !!hoverLit.value && !hoverLit.value.has(id)
}

function litOf(id) {
  return !!hoverLit.value && hoverLit.value.has(id) && hoverId.value !== id
}

function boxStyle(box) {
  return { width: `${box.width}px`, height: `${box.height}px` }
}

const nodes = computed(() => {
  const out = [...backdrops.value]
  for (const n of input.value.nodes) {
    const box = boxes.value.get(n.id)
    if (!box) continue
    const node = { id: n.id, type: n.kind, position: { x: box.x, y: box.y }, style: boxStyle(box), connectable: n.kind === "stage" }
    const common = { dimmed: isDim(n.id), lit: litOf(n.id), open: !!props.view.opened[n.id], headHeight: closedBoxes.value.get(n.id).height }
    if (n.kind === "privileged") {
      node.selected = props.view.selection?.id === n.id
      node.data = { ...common, target: { kind: "creature", item: n.creature }, creature: n.creature }
    } else if (n.kind === "hub") {
      node.selectable = false
      node.data = { ...common, count: n.count }
    } else if (n.kind === "stage") {
      node.selected = props.view.selection?.id === n.id
      node.data = { ...common, target: { kind: "creature", item: n.creature }, creature: n.creature, rooms: n.rooms, inlets: n.inlets, outlets: n.outlets, wireChips: n.wireChips, showHost: input.value.multiHost }
    } else {
      node.selected = props.view.selection?.id === n.id
      node.data = { ...common, target: { kind: "group", item: n.group }, group: n.group, memberStatuses: [], onToggleCollapse: props.view.toggleCollapse }
    }
    out.push(node)
  }
  // A bundle label names the channel a whole fan of arrows carries; it follows the drawing, not a drag.
  const endsOf = (b) => input.value.edges.filter((e) => b.members.includes(e.id)).flatMap((e) => [e.source, e.target])
  for (const b of input.value.bundles) {
    const ends = endsOf(b)
    const by = sharedShift(closedBoxes.value, boxes.value, ends)
    if (!labels.value.has(b.id) || !by || ends.some((id) => props.view.positionOverrides[id])) continue
    const at = labels.value.get(b.id)
    const size = labelSize(b.text)
    out.push({ id: b.id, type: "bundleLabel", position: { x: at.x + by.x - size.width / 2, y: at.y + by.y - size.height / 2 }, style: boxStyle(size), draggable: false, selectable: false, connectable: false, zIndex: 5, data: { text: b.text, dimmed: b.members.every((id) => isDim(id)) } })
  }
  return out
})

// The axis work flows along in the chosen layout; direct links enter cards across it.
const flowAxis = computed(() => (/^flow-down/.test(props.view.layoutInfo?.chosen || "") ? "down" : "right"))

// Side routes depend only on the boxes and the axis, so hover and selection never recompute them.
const sideRoutes = computed(() => {
  const out = new Map()
  const obstacles = [...boxes.value.values()]
  for (const e of input.value.edges) {
    if (!e.side || !boxes.value.has(e.source) || !boxes.value.has(e.target)) continue
    out.set(e.id, sideRoute(boxes.value.get(e.source), boxes.value.get(e.target), flowAxis.value, obstacles))
  }
  return out
})

const edges = computed(() =>
  input.value.edges
    .filter((e) => !e.layoutOnly && boxes.value.has(e.source) && boxes.value.has(e.target))
    .map((e) => {
      const [source, target] = flowEndpoints(e)
      const laid = !e.side && !props.view.positionOverrides[source] && !props.view.positionOverrides[target] && routes.value.get(e.id)
      const way = laid ? stretched(laid, labels.value.get(e.id), endBoxes(source, target)) : null
      const points = e.side ? sideRoutes.value.get(e.id) : way?.points || orthogonalRoute(boxes.value.get(source), boxes.value.get(target))
      return edgeElement(e, {
        source,
        target,
        points,
        labelPos: way?.label || null,
        selected: props.view.selection?.id === e.id,
        dimmed: isDim(e.id),
        lit: !!hoverLit.value && hoverLit.value.has(e.id),
        label: flowLabel(e),
        menu: true,
      })
    }),
)

function nameOf(id) {
  const node = nodeById.value.get(id)
  if (node?.kind === "hub") return t("graph.flow.hub", { n: node.count })
  return node?.group ? groupTitle(node.group, t) : node?.creature?.name || id
}

function wordsOf(id) {
  const edge = input.value.edges.find((e) => e.id === id)
  return !edge || card.value?.id === id ? [] : lineWords(edge, { nameOf, itemOf: (of) => props.view.index.get(of)?.item, t })
}

defineExpose(exposed)
</script>
