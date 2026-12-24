<template>
  <FlowHost ref="host" :flow-id="flowId" :view="view" :actions="actions" :nodes="nodes" :edges="edges" :node-types="nodeTypes" :fit-signal="fitSignal" :picture="picture" :layout-ends="layoutEnds" :layout-error="layoutError" :arranging="input.nodes.length > 0" :line-words="wordsOf" @fit="$emit('fit')" @hover="hoverId = $event" @menu="$emit('menu', $event)" @open-chat="onOpen" @show-card="showCard" @request-delete="$emit('request-delete')" @focus-search="$emit('focus-search')">
    <PlaceCard v-if="card && (subject || card.request)" :view="view" :actions="actions" :at="cardAt" :subject="subject" :request="card.request" @ask="ask" @close="closeCard" @went="goTo" />
  </FlowHost>
</template>

<script setup>
import { computed, markRaw, ref } from "vue"

import PlaceCard from "@/features/graph/canvas/opened/PlaceCard.vue"
import { useInPlace } from "@/features/graph/canvas/opened/useInPlace"
import TierCardNode from "@/features/graph/views/tiers/TierCardNode.vue"
import TreeRootNode from "@/features/graph/views/tiers/TreeRootNode.vue"
import FlowHost from "@/features/graph/views/shared/FlowHost.vue"
import { edgeElement } from "@/features/graph/views/shared/elements"
import { useViewLayout } from "@/features/graph/live/useViewLayout"
import { layoutGraph } from "@/features/graph/model/layout/auto"
import { neighbourhoodOf } from "@/features/graph/model/data/projection"
import { sizeOf } from "@/features/graph/model/layout/place/elk"
import { stretched } from "@/features/graph/model/layout/place/room"
import { bracketRoutes } from "@/features/graph/model/layout/place/tree"
import { lineWords } from "@/features/graph/model/line"
import { buildTierInput } from "@/features/graph/model/views/tiers"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
  flowId: { type: String, required: true },
})
defineEmits(["fit", "request-delete", "focus-search", "menu"])

const { t } = useI18n()
const host = ref(null)
const hoverId = ref(null)
const nodeTypes = { tier: markRaw(TierCardNode), user: markRaw(TreeRootNode), session: markRaw(TreeRootNode) }

const input = computed(() => buildTierInput(props.view.projection))
const structure = computed(() => {
  const i = input.value
  return `${i.nodes.map((n) => n.id).join(",")}|${i.edges.map((e) => e.id).join(",")}|${props.view.layoutNonce}`
})
const fitScope = computed(() => `${props.view.effectiveSessionId || "*"}|${props.view.layoutNonce}|${props.view.sample || ""}`)

const {
  boxes: closedBoxes,
  routes,
  layoutError,
  fitSignal,
  layoutEnds,
  picture,
} = useViewLayout({
  view: props.view,
  input,
  structure,
  run: (i, ctx) => layoutGraph(i, "tiers", ctx),
  sizeOf,
  fitScope,
})

const nodeById = computed(() => new Map(input.value.nodes.map((n) => [n.id, n])))
const { boxes, card, subject, cardAt, closeCard, ask, showCard, goTo, onOpen, exposed } = useInPlace({
  view: props.view,
  host,
  closed: closedBoxes,
  kindOf: (id) => (nodeById.value.get(id)?.creature ? "creature" : null),
  lines: () => props.view.projection.edges,
  drawn: () => ({ nodes: nodes.value, edges: edges.value }),
})

const hoverLit = computed(() => (hoverId.value && !props.view.opened[hoverId.value] ? neighbourhoodOf(hoverId.value, input.value.nodes, input.value.edges) : null))

function nameOf(id) {
  return props.view.index.get(id)?.item?.name || id
}

/** A sign on a card names a channel or a wire, which has no place of its own here. */
function onSign(kind, id, event) {
  props.view.select(kind, id)
  showCard(host.value.toFlow({ x: event.clientX, y: event.clientY }), { id })
}

function isDim(id) {
  return props.view.projection.dimmed.has(id) || (!!hoverLit.value && !hoverLit.value.has(id))
}

const nodes = computed(() => {
  const out = []
  for (const n of input.value.nodes) {
    const box = boxes.value.get(n.id)
    if (!box) continue
    const node = {
      id: n.id,
      type: n.kind,
      position: { x: box.x, y: box.y },
      style: { width: `${box.width}px`, height: `${box.height}px` },
      connectable: false,
    }
    if (n.kind === "tier") {
      node.selected = props.view.selection?.id === n.id
      node.data = {
        target: { kind: "creature", item: n.creature },
        creature: n.creature,
        wiresOut: n.wiresOut,
        showHost: input.value.multiHost,
        nameOf,
        onSelect: onSign,
        open: !!props.view.opened[n.id],
        headHeight: closedBoxes.value.get(n.id).height,
        dimmed: isDim(n.id),
        lit: !!hoverLit.value && hoverLit.value.has(n.id) && hoverId.value !== n.id,
      }
    } else {
      node.selectable = false
      node.data = { kind: n.kind, label: n.label || "", dimmed: isDim(n.id) }
    }
    out.push(node)
  }
  return out
})

// A dragged card's connectors fall back to brackets from the current boxes, so the tree keeps its shape.
const brackets = computed(() => bracketRoutes(input.value.edges, boxes.value))

function pointsOf(e) {
  const moved = props.view.positionOverrides[e.source] || props.view.positionOverrides[e.target]
  const laid = !moved && routes.value.get(e.id)
  const endBoxes = [e.source, e.target].map((id) => [closedBoxes.value.get(id), boxes.value.get(id)])
  return laid ? stretched(laid, null, endBoxes).points : brackets.value.get(e.id)
}

const edges = computed(() =>
  input.value.edges
    .filter((e) => boxes.value.has(e.source) && boxes.value.has(e.target))
    .map((e) =>
      edgeElement(e, {
        source: e.source,
        target: e.target,
        points: pointsOf(e),
        lit: !!hoverLit.value && hoverLit.value.has(e.id),
        dimmed: !!hoverLit.value && !hoverLit.value.has(e.id),
        menu: false,
      }),
    ),
)

function titleOf(id) {
  const node = nodeById.value.get(id)
  if (node?.kind === "user") return t("graph.tiers.user")
  return node?.label || nameOf(id)
}

function wordsOf(id) {
  const edge = input.value.edges.find((e) => e.id === id)
  return edge ? lineWords(edge, { nameOf: titleOf, itemOf: () => null, t }) : []
}

defineExpose(exposed)
</script>
