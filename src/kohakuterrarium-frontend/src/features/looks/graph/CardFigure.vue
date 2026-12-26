<template>
  <span v-if="actor" ref="root" hidden />
  <Teleport v-if="actor && layer" :to="layer">
    <div class="card-figure" :class="{ 'is-right': end.side === 'right', 'is-inside': end.inside }" :style="place" aria-hidden="true" data-test="node-look" :data-up="up">
      <Transition name="card-figure">
        <span v-if="up" class="card-figure__rise"><ActingFigure ref="figure" :look="looks[end.look].value" :situation="situation" :stopped="!!creature.interrupted" :holds="holds" :size="end.size" :stage="stage" @greeted="wake" @away="onHer = false" /></span>
      </Transition>
      <HelperAnimals v-if="up && end.helpers && creature.helpers" class="card-figure__helpers" :subagents="those('subagents')" :commands="those('commands')" :height="animals" />
    </div>
  </Teleport>
</template>

<script>
import { shallowReactive } from "vue"

import { createStage } from "@/features/looks/play/stage"

// At most three creatures of the graph move at once.
const stage = createStage(3)
// Where figures stand by themselves, by figure: `{layer, boxes, asks}`.
const standing = shallowReactive(new Map())
function stand(who, at) {
  const { boxes, asks } = standing.get(who) || {}
  if (asks !== at.asks || JSON.stringify(boxes) !== JSON.stringify(at.boxes)) standing.set(who, at)
}
</script>

<script setup>
import { computed, inject, onBeforeUnmount, ref, shallowRef, watch, watchPostEffect } from "vue"
import { useNode } from "@vue-flow/core"

import { useOwnFlow } from "@/design/dom/ownFlow"
import { shownStatus } from "@/state/sessions/members/creatureStatus"
import { figureOfGem, gemOfCreature } from "@/state/gems/ofCreature"
import { situationOf } from "@/features/looks/play/situation"
import { lookOf } from "@/features/looks/store/catalog"
import { looksShown } from "@/features/looks/store/shown"
import ActingFigure from "@/features/looks/figure/ActingFigure.vue"
import { FIRST_ROW, boxesAt, edgeAbove, freePlace, isUnder, leastAt, lineEnds, placeInside, sizeAt } from "@/features/looks/graph/standing"
import HelperAnimals from "@/features/looks/helpers/HelperAnimals.vue"
import { useSleep } from "@/features/looks/play/useSleep"

/**
 * A creature with its card in the graph while something happens to it: standing on the
 * upper edge where there is room for all of her, above the head of a group on the edge
 * of the group, else in the card, on its lower edge at the right end, until the pointer
 * comes to the card. She never touches the card of another, the head of a group, a port
 * or the end of a line. Where she stands in the card, what she covers of
 * `data-soft` fades and `data-words` stays free. An idle one comes up while the pointer
 * is on a card with room above it, or on her.
 */
const props = defineProps({
  creature: { type: Object, required: true },
  dimmed: { type: Boolean, default: false },
  // The card shows the conversation, where the creature has its own place.
  open: { type: Boolean, default: false },
})
const STATES = { asks: "waiting", busy: "processing", paused: "stopped", stopped: "stopped", error: "failed", away: "away", idle: "idle" }
const PORTS = ".kt-graph-port:not(.kt-graph-port--hidden)"
const AFTER_MS = 9000
// A still picture that stretches a little.
const PLAIN_TALL = 1.05
const me = Symbol("figure")
// The graph brings a new `creature` again and again; her look stays the same one, and what she plays goes on.
const named = computed(() => props.creature.look)
const actor = computed(() => (looksShown.value && lookOf(named.value)) || null)

const those = (kind) => Array.from({ length: props.creature.helpers[kind] || 0 }, (_, at) => ({ id: `${kind}:${at}`, name: "" }))
const sizeOver = (names, key) => Math.max(1, ...names.map((name) => actor.value?.loops[name]?.[key] || 1))
/** Her look without the loops in `without` and without the acts that are larger than those in `names`. */
function sized(names, without = []) {
  const fits = ([name, { ms, tall, width }]) => !without.includes(name) && (ms.length > 1 || name === "sleep" || (tall <= sizeOver(names, "tall") && width <= sizeOver(names, "width")))
  return { ...actor.value, loops: Object.fromEntries(Object.entries(actor.value.loops).filter(fits)) }
}
const ALL = ["work", "busy", "wait"]
const CALM = ["work", "wait"]
const looks = {
  full: computed(() => sized(ALL)),
  // Without her strong loop, which takes the most room.
  calm: computed(() => sized(CALM, ["busy"])),
  // Only what stands still, where nothing larger has room.
  plain: computed(() => ({ ...actor.value, loops: {}, acts: {} })),
}
const jobs = computed(() => (props.creature.helpers?.subagents || 0) + (props.creature.helpers?.commands || 0))
const state = computed(() => STATES[shownStatus(props.creature)] || "idle")
const asks = computed(() => state.value === "waiting")
const { holds, sleep } = figureOfGem(() => gemOfCreature(props.creature.sessionId, props.creature.id))
const { asleep, wake } = useSleep(() => ["idle", "failed"].includes(state.value), sleep)
// She stays for a moment after work, to be glad or sorry.
const lingers = ref(false)
watch(state, (now, before, onCleanup) => {
  lingers.value = before === "processing" && ["idle", "failed"].includes(now)
  const timer = setTimeout(() => (lingers.value = false), AFTER_MS)
  onCleanup(() => clearTimeout(timer))
})
const situation = computed(() => situationOf(state.value, asleep.value))

const root = ref(null)
const { node } = useNode()
// She lies above every card, so the card over hers does not hide her.
const layer = ref(null)
const place = computed(() => {
  const { x, y } = node.computedPosition
  const { size, out, inside, round, wide = 1, lift = 0 } = end.value
  return { "--size": `${size}px`, "--out": `${out}px`, "--round": round, "--past": `${(size * (wide - 1)) / 2}px`, left: `${x}px`, top: `${inside ? y + node.dimensions.height : y - lift}px`, width: `${node.dimensions.width}px`, opacity: props.dimmed || pulling.value || onPort.value ? 0.25 : 1 }
})
const pull = inject("ktPortPull", null)
// A line pulled from a port is seen through her.
const pulling = computed(() => !!pull?.state.from)
const onCard = ref(false)
// The pointer went from the card to her.
const onHer = ref(false)
const pointed = computed(() => onCard.value || onHer.value)
const figure = ref(null)
watch(figure, () => (onHer.value = false))
// So are the words of a port the pointer is on.
const onPort = ref(false)
const { getEdges, getNodes, viewport } = useOwnFlow()
const size = computed(() => sizeAt(viewport.value.zoom))
const animals = computed(() => Math.round(end.value.size * 0.36))
// What she may need, the most first: with her helpers, without them, without her strong loop, only her still picture.
const helped = computed(() => {
  const small = Math.round(size.value * 0.36)
  return { beside: Math.min(jobs.value, 6) * small * 1.6, low: small + 4 }
})
const forms = computed(() => {
  const form = (look, names, more) => ({ size: size.value, tall: sizeOver(names, "tall"), wide: sizeOver(names, "width"), look, ...more })
  const all = form("full", ALL)
  return [...(jobs.value ? [{ ...all, ...helped.value, helpers: true }] : []), all, form("calm", CALM), form("plain", [], { tall: PLAIN_TALL })]
})

const FAR = 1e6
const acts = computed(() => !!actor.value && !props.open && (lingers.value || ["waiting", "processing"].includes(state.value)))

/** What lies around her card and in it, as boxes in units of the graph. */
function around(card) {
  const mine = root.value.parentElement
  const own = mine.getBoundingClientRect()
  const scale = own.width / card.width
  const boxOf = (el) => {
    const box = el.getBoundingClientRect()
    return { x: card.x + (box.left - own.left) / scale, y: card.y + (box.top - own.top) / scale, width: box.width / scale, height: box.height / scale }
  }
  const boxes = (el, names) => [...el.querySelectorAll(names)].map(boxOf)
  const others = []
  const groups = []
  const reach = size.value * 2 + FIRST_ROW
  for (const { id, type, computedPosition: at, dimensions } of getNodes.value) {
    if (id === node.id || at.y >= card.y + card.height || at.y + dimensions.height <= card.y - reach) continue
    if (at.x >= card.x + card.width + reach || at.x + dimensions.width <= card.x - reach) continue
    const other = layer.value.querySelector(`.vue-flow__node[data-id="${CSS.escape(id)}"]`)
    // A group lies behind its members; only its head is in the way.
    ;(type === "group" ? groups : others).push({ ...at, ...dimensions })
    if (other) others.push(...boxes(other, type === "group" ? ".kt-graph-backdrop-head" : PORTS))
  }
  const { y, zoom } = viewport.value
  others.push({ x: -FAR, y: -y / zoom - FAR, width: 2 * FAR, height: FAR })
  const figures = [...standing.entries()].filter(([who, at]) => who !== me && at.layer === layer.value && (at.asks || !asks.value)).flatMap(([, at]) => at.boxes)
  const held = [...getEdges.value.flatMap(({ data }) => lineEnds(data)), ...boxes(mine, PORTS), ...figures]
  return { others, held, boxOf, lift: edgeAbove(card, groups), words: boxes(mine, "[data-words]"), soft: boxes(mine, "[data-soft]"), menu: node.selected ? boxes(mine, ".kt-graph-more") : [] }
}

/** Her place on or in `card`, null for none. */
function findPlace(card, { others, held, words, soft, menu, lift }) {
  for (const rise of lift ? [0, lift] : [0]) {
    for (const form of forms.value) {
      const at = freePlace({ ...card, y: card.y - rise }, form, [...others, ...held], stands)
      if (at) return { ...form, ...at, lift: rise }
    }
  }
  if (!acts.value) return null
  for (const form of forms.value.filter(({ helpers }) => !helpers)) {
    const at = placeInside(card, { ...form, ...helped.value }, leastAt(viewport.value.zoom), { others, words, soft, held: [...held, ...menu] })
    if (at) return { ...form, ...at, inside: true, round: getComputedStyle(root.value.parentElement).borderBottomRightRadius }
  }
  return null
}

const found = shallowRef(null)
// She leaves where she stood.
const end = shallowRef({ side: "left", out: 0, size: size.value, look: "full" })
const wanted = computed(() => !!found.value && (found.value.inside ? !pointed.value : acts.value || !pulling.value))
// While the graph is zoomed none comes up for a moment; who is up stays.
const zoom = computed(() => viewport.value.zoom)
const settled = ref(true)
let settling = 0
watch(zoom, () => {
  settled.value = false
  clearTimeout(settling)
  settling = setTimeout(() => (settled.value = true), 200)
})
const up = ref(false)
watch([wanted, settled], () => (up.value = wanted.value && (up.value || settled.value)), { immediate: true, flush: "sync" })
let stands = ""
// While a card is dragged she stays where she stands, until a card comes under her.
const parts = inject("ktGraphParts", null)
const dragged = computed(() => Object.keys(parts?.view.dragPositions || {}).length > 0)
let last = null
function stays(card) {
  if (!dragged.value || last?.forms !== forms.value || last.acts !== acts.value) return false
  if (!last.at) return !last.driven
  if (last.at.lift) return false
  const cards = getNodes.value.filter(({ id, type }) => id !== node.id && type !== "group")
  return !isUnder(
    cards.map((n) => ({ ...n.computedPosition, ...n.dimensions })),
    card,
    last.at,
  )
}

watchPostEffect(() => {
  const { width, height } = node.dimensions
  if (!layer.value || !width || props.open || !(acts.value || pointed.value)) {
    found.value = last = null
    stands = ""
    standing.delete(me)
    fade([])
    return
  }
  const card = { ...node.computedPosition, width, height }
  if (stays(card)) {
    if (last.at && !last.at.inside && acts.value) stand(me, { layer: layer.value, asks: asks.value, boxes: boxesAt(last.at.side, card, last.at, last.at.out) })
    return
  }
  const near = around(card)
  const at = findPlace(card, near)
  last = { at, forms: forms.value, acts: acts.value, driven: dragged.value }
  found.value = at
  stands = at && !at.inside ? at.side : ""
  if (at && JSON.stringify(at) !== JSON.stringify(end.value)) end.value = at
  fade(at?.inside && up.value ? coveredIn(card, at, near.boxOf) : [])
  if (!at || at.inside || !acts.value) standing.delete(me)
  else stand(me, { layer: layer.value, asks: asks.value, boxes: boxesAt(at.side, { ...card, y: card.y - at.lift }, at, at.out) })
})

let faded = []
/** Takes away the words of her card that she covers, each as a whole, and brings the others back. */
function fade(under) {
  for (const el of faded) if (!under.includes(el)) delete el.dataset.under
  for (const el of under) el.dataset.under = ""
  faded = under
}
/** The words she covers where she stands in `card`. */
function coveredIn(card, { size: now, out, wide }, boxOf) {
  const from = card.x + card.width - 10 + out - (now * (wide + 1)) / 2
  return [...root.value.parentElement.querySelectorAll("[data-soft]")].filter((el) => {
    const { x, width } = boxOf(el)
    return x + width > from
  })
}
onBeforeUnmount(() => {
  clearTimeout(settling)
  standing.delete(me)
  fade([])
})
watch(
  () => root.value?.parentElement,
  (card, _, onCleanup) => {
    if (!card) return
    layer.value = card.closest(".vue-flow__transformationpane")
    const on = () => (onCard.value = true)
    const off = ({ clientX: x, clientY: y }) => {
      onHer.value = !!figure.value?.holds({ x, y })
      onCard.value = onPort.value = false
    }
    const over = (event) => (onPort.value = !!event.target.closest(PORTS))
    card.addEventListener("pointerenter", on)
    card.addEventListener("pointerleave", off)
    card.addEventListener("pointerover", over)
    onCleanup(() => {
      card.removeEventListener("pointerenter", on)
      card.removeEventListener("pointerleave", off)
      card.removeEventListener("pointerover", over)
    })
  },
)
</script>

<style scoped>
.card-figure {
  position: absolute;
  z-index: 2000;
  display: flex;
  align-items: flex-end;
  gap: 6px;
  box-sizing: border-box;
  height: calc(var(--size) * 1.4);
  transition: opacity 0.15s;
  padding: 0 10px;
  margin-top: calc(var(--size) * -1.4);
  /* The edge hides what is below it; to the sides she may reach past her card. */
  clip-path: inset(0 -20rem);
  translate: calc(var(--out) * -1);
  pointer-events: none;
}
.card-figure.is-right {
  flex-direction: row-reverse;
  translate: var(--out);
}
.card-figure.is-inside {
  clip-path: inset(-20rem 1px 1px round 0 0 var(--round) var(--round));
}
.card-figure.is-inside .card-figure__helpers {
  margin-right: calc(var(--past) - 6px);
}
.card-figure :deep(*) {
  pointer-events: none;
}
.card-figure__rise {
  display: block;
  line-height: 0;
}
.card-figure__helpers {
  margin-bottom: 4px;
}
.card-figure-enter-active,
.card-figure-leave-active {
  transition: transform 0.22s cubic-bezier(0.3, 1.3, 0.5, 1);
}
.card-figure-enter-from,
.card-figure-leave-to {
  transform: translateY(140%);
}
@media (prefers-reduced-motion: reduce) {
  .card-figure-enter-active,
  .card-figure-leave-active {
    transition: none;
  }
}
:global([data-soft]) {
  transition: opacity 0.15s;
}
:global([data-soft][data-under]) {
  opacity: 0;
}
</style>
