<template>
  <FlowHost ref="host" :flow-id="flowId" :view="view" :actions="actions" :nodes="nodes" :edges="edges" :node-types="nodeTypes" :fit-signal="fitSignal" :above="above" :picture="picture" :layout-ends="layoutEnds" :layout-error="layoutError" :arranging="input.nodes.length > 0" :line-words="wordsOf" connectable :fit-min-zoom="0.85" @fit="$emit('fit')" @hover="hoverId = $event" @menu="$emit('menu', $event)" @open-chat="onOpen" @show-card="showCard" @request-delete="$emit('request-delete')" @quick-add="$emit('quick-add', $event)" @focus-search="$emit('focus-search')">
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
import { backdropElements, edgeElement, kindsOnce } from "@/features/graph/views/shared/elements"
import { useLines } from "@/features/graph/live/useLines"
import { useViewLayout } from "@/features/graph/live/useViewLayout"
import { groupTitle } from "@/features/graph/graphTheme"
import { neighbourhoodOf } from "@/features/graph/model/data/projection"
import { layoutGraph } from "@/features/graph/model/layout/auto"
import { labelSize, sizeOf } from "@/features/graph/model/layout/place/elk"
import { creaturesOf, withFigures } from "@/features/graph/model/layout/place/figures"
import { directionOf, throughPorts, withHeadroom } from "@/features/graph/model/layout/route/ports"
import { lineWords } from "@/features/graph/model/line"
import { buildFlowInput, flowLabel } from "@/features/graph/model/views/flow"
import { looksShown } from "@/features/looks/store/shown"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
  flowId: { type: String, required: true },
})
defineEmits(["fit", "request-delete", "quick-add", "focus-search", "menu"])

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
    .join(",")}|${i.bundles.map((b) => `${b.id}:${b.text}`).join(",")}|${props.view.layoutNonce}|${looksShown.value}`
})
const fitScope = computed(() => `${props.view.effectiveSessionId || "*"}|${props.view.projection.groupBy}|${props.view.layoutNonce}|${props.view.sample || ""}|${props.view.privilegedLinks}|${looksShown.value}`)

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
  input,
  structure,
  run: async (i, ctx) => {
    const laid = await layoutGraph(i, "flow", ctx)
    return throughPorts(i, looksShown.value ? withFigures(laid, i, creaturesOf(i), props.view.viewportSize) : laid, ctx)
  },
  sizeOf,
  fitScope,
})

const nodeById = computed(() => new Map(input.value.nodes.map((n) => [n.id, n])))
const { boxes, heldId, card, subject, cardAt, closeCard, ask, showCard, goTo, onOpen, exposed } = useInPlace({
  view: props.view,
  host,
  closed: closedBoxes,
  kindOf: (id) => (nodeById.value.get(id)?.creature ? "creature" : null),
  lines: () => input.value.edges,
  drawn: () => ({ nodes: nodes.value, edges: edges.value }),
})
const drawing = computed(() => (input.value.ports ? { ...input.value, groups: withHeadroom(input.value.groups, directionOf(chosen.value)) } : input.value))
const { direction, lines, labels, isLabelled, drawnBy } = useLines({ view: props.view, drawing, closed: closedBoxes, boxes, heldId, routes, chosen })

const backdrops = computed(() => backdropElements(drawing.value.groups, boxes.value, props.view))

const hoverLit = computed(() => (hoverId.value && !props.view.opened[hoverId.value] ? neighbourhoodOf(hoverId.value, input.value.nodes, input.value.edges) : null))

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
    const common = { dimmed: isDim(n.id), lit: litOf(n.id), open: !!props.view.opened[n.id], headHeight: closedBoxes.value.get(n.id).height, direction: direction.value }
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
  // A bundle label names the channel a whole fan of arrows carries.
  for (const b of input.value.bundles) {
    const at = labels.value.get(b.id)
    if (!at) continue
    const size = labelSize(b.text)
    out.push({ id: b.id, type: "bundleLabel", position: { x: at.x - size.width / 2, y: at.y - size.height / 2 }, style: boxStyle(size), draggable: false, selectable: false, connectable: false, zIndex: 5, data: { text: b.text, dimmed: b.members.every((id) => isDim(id)) } })
  }
  return out
})

const edges = computed(() =>
  kindsOnce(
    lines.value
      .filter((e) => !e.layoutOnly && boxes.value.has(e.source) && boxes.value.has(e.target))
      .map((e) =>
        edgeElement(e, {
          ...drawnBy(e),
          selected: props.view.selection?.id === e.id,
          dimmed: isDim(e.id),
          lit: !!hoverLit.value && hoverLit.value.has(e.id),
          label: isLabelled(e) ? flowLabel(e) : "",
          told: !!flowLabel(e) && !isLabelled(e),
          menu: true,
        }),
      ),
  ),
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
