<template>
  <div ref="edge" class="edge-figure" :style="{ height: `${size * TALLEST}px` }" aria-hidden="true" data-test="edge-figure" :data-up="up">
    <span class="edge-figure__seat" :class="{ 'is-down': !up }" :style="{ right: `${right}px`, width: `${size}px`, height: `${size}px` }">
      <ActingFigure ref="figure" :look="look" :situation="situation" :stopped="stopped" :holds="holds" :rests="!up" :size="size" :free="MARGIN" @greeted="$emit('greeted')" />
    </span>
    <HelperAnimals v-if="up && animals" class="edge-figure__helpers" :style="{ right: `${right + size + BESIDE}px` }" :subagents="helpers.subagents" :commands="helpers.commands" :height="animals" />
    <GraphContextMenu v-if="menu" :x="menu.x" :y="menu.y" :items="entries" @pick="pick" @close="menu = null" />
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import GraphContextMenu from "@/design/menu/GraphContextMenu.vue"
import ActingFigure from "@/features/looks/figure/ActingFigure.vue"
import { behind } from "@/features/looks/chat/behind"
import { useFigureMenu } from "@/features/looks/chat/figureMenu"
import HelperAnimals from "@/features/looks/helpers/HelperAnimals.vue"
import { chatSize } from "@/features/looks/store/shown"
import { rowHeight, rowWidth } from "@/features/looks/helpers/animals"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The creature of a conversation leaning on the upper edge of what lies below
 * the transcript, at the right end, with its helpers beside it. The pointer
 * goes through all of them; a right click or a long press on her offers another look and to have no figure in the chats. The conversation ends above her. She stands left of the dock
 * and of its open window, and goes below the edge while there is no room beside them, the
 * reader is further up, the composer is tall, a panel on it covers her, a greeting reaches behind her or the
 * conversation is too low for her, as above a keyboard.
 */
const props = defineProps({
  look: { type: Object, required: true },
  situation: { type: String, required: true },
  stopped: { type: Boolean, default: false },
  holds: { type: String, default: "" },
  helpers: { type: Object, required: true },
  size: { type: Number, required: true },
  // The scrolling element of the transcript.
  transcript: { type: Object, default: null },
  // What stands there instead while the conversation is empty.
  greeting: { type: Object, default: null },
  reading: { type: Boolean, default: false },
  // Whether a panel stands open on the composer.
  covered: { type: Boolean, default: false },
  // Whether the user may give her another look.
  changes: { type: Boolean, default: false },
})
const emit = defineEmits(["greeted", "change"])
const { t } = useI18n()

// The height of the largest loop, in sizes of the leaning picture.
const TALLEST = 1.4
// The part of a conversation's height that she may take from its lines.
const SHARE = 2 / 3
// The air around her that lines keep free, in the same sizes.
const AIR = 0.05
const MARGIN = 12
const BESIDE = 12
// A composer that has grown by this much leaves her no room.
const GROWN = 90
// The dock gets wider and narrower as jobs come and go; she moves only in steps of this.
const DOCK_STEP = 200
const ROOM = "--kt-figure-room"
// A line behind her for longer than this was brought there by the reader.
const STAYS_MS = 200
// How long the page says how she comes back.
const HIDDEN_MS = 8000

const edge = ref(null)
const grown = ref(false)
const covers = ref(false)
// The width at the right end that the dock and its window take while they lie on the composer.
const docked = ref(0)
const squeezed = ref(false)
const low = ref(false)
const under = ref(false)
const right = computed(() => MARGIN + docked.value)
// The width of the edge she stands on.
const wide = ref(Infinity)
const helping = computed(() => ({ subagents: props.helpers.subagents.length, commands: props.helpers.commands.length }))
const animals = computed(() => rowHeight(helping.value, Math.round(props.size * 0.36), wide.value - right.value - props.size - BESIDE))
const beside = computed(() => (animals.value ? rowWidth(helping.value, animals.value) : 0))
const further = ref(false)
const up = computed(() => !further.value && !grown.value && !covers.value && !squeezed.value && !low.value && !under.value)
// Whether she was on the page in a frame yet.
let drawn = false
onMounted(() => requestAnimationFrame(() => (drawn = true)))
// The end of the conversation leaves the view for a moment when rows change; a reader who comes
// back to a place further up never sees her there.
watch(
  () => props.reading,
  (reading, _, onCleanup) => {
    if (!reading || !drawn) return (further.value = reading)
    const timer = setTimeout(() => (further.value = true), STAYS_MS)
    onCleanup(() => clearTimeout(timer))
  },
  { immediate: true },
)

const figure = ref(null)
const menu = ref(null)
useFigureMenu(
  (at) => up.value && !!figure.value?.meets(at),
  (at) => (menu.value = at),
)
const entries = computed(() => [...(props.changes ? [{ id: "look", label: t("looks.change"), icon: "i-carbon-color-palette" }] : []), { id: "hide", label: t("looks.hideHere"), icon: "i-carbon-view-off" }])
function pick(id) {
  menu.value = null
  if (id === "look") return emit("change")
  chatSize.value = "none"
  ElMessage({ message: t("looks.hidden"), type: "info", duration: HIDDEN_MS })
}

let frame = 0
let since = 0
let kept = 0
// The list of rows that was told so.
let told = null
// A conversation that has just come into view has her room at once.
let fresh = true
function measure() {
  frame = 0
  const view = props.transcript
  const list = view?.firstElementChild
  // What is not on the page measures zero: its conversation keeps the room for when it is seen again.
  if (!edge.value?.offsetWidth) return
  const place = edge.value.getBoundingClientRect()
  wide.value = edge.value.offsetWidth
  makeWay(place)
  under.value = props.covered && liesUnder()
  if (!list && !props.greeting) return
  // Rects are zoomed px under the UI zoom.
  const zoom = place.width / edge.value.offsetWidth || 1
  const { size } = props
  const her = place.right - (right.value + size) * zoom
  const side = size * AIR * zoom
  const tall = Math.max(1, props.look.loops.work?.tall || 1) + AIR
  const boxes = [{ left: her - side, right: her + size * zoom + side, height: size * tall * zoom }]
  if (beside.value) boxes.push({ left: her - (BESIDE + beside.value) * zoom, right: her, height: (animals.value + 12) * zoom })
  low.value = !!list && boxes[0].height / zoom > view.clientHeight * SHARE
  if (!list) {
    const words = props.greeting.lastElementChild?.getBoundingClientRect().bottom
    return (covers.value = behind(props.greeting, boxes, place.bottom, words) > 0)
  }
  const end = view.getBoundingClientRect().bottom - parseFloat(getComputedStyle(view).paddingBottom) * zoom
  const over = end - place.bottom + boxes[0].height
  const room = low.value ? 0 : Math.max(0, Math.ceil(over / zoom))
  if (room !== kept || list !== told) {
    list.style.setProperty(`${ROOM}-ease`, room > kept && !fresh ? "0.3s" : "0s")
    list.style.setProperty(ROOM, `${room}px`)
    kept = room
    told = list
    fresh = false
  }

  // With the reader further up she is down whatever stands there.
  if (props.reading) return (since = 0)
  const last = list.lastElementChild
  const covered = !!last && view.scrollHeight - view.scrollTop - view.clientHeight > 2 && behind(list, boxes, place.bottom, last.getBoundingClientRect().bottom) > 2
  if (!covered) return (covers.value = !!(since = 0))
  since ||= performance.now()
  covers.value = performance.now() - since > STAYS_MS
  if (!covers.value) measureSoon()
}
function measureSoon() {
  frame ||= requestAnimationFrame(measure)
}
/** Before what changed its size is drawn. */
function measureNow() {
  cancelAnimationFrame(frame)
  measure()
}
watch([() => props.size, () => props.greeting, () => props.reading, () => props.covered, right, beside], measureSoon, { flush: "post" })

// Holds the dock and, while one is open, the window above it.
let stack = null
/** Moves her out of the way of the dock and its window while they lie beside `place`, on the composer. */
function makeWay(place) {
  const column = edge.value.parentElement.getBoundingClientRect()
  const zoom = column.width / edge.value.parentElement.offsetWidth || 1
  let taken = 0
  for (const part of stack?.children || []) {
    const box = part.getBoundingClientRect()
    if (!box.width || box.top >= column.bottom || box.bottom <= place.top) continue
    const over = (column.right - box.left) / zoom
    if (over > 0) taken = Math.max(taken, part.dataset.test === "v2-dock-slot" ? Math.ceil(over / DOCK_STEP) * DOCK_STEP : Math.ceil(over))
  }
  docked.value = taken
  squeezed.value = taken > 0 && MARGIN + taken + props.size > place.width / zoom
}

/** Whether the panel on the composer reaches over her place. */
function liesUnder() {
  const panel = edge.value.parentElement.querySelector("[data-over-composer]")?.getBoundingClientRect()
  const place = edge.value.getBoundingClientRect()
  const zoom = place.width / edge.value.offsetWidth || 1
  return !!panel && panel.right > place.right - (right.value + props.size) * zoom
}

let sizes = null
let parts = null
onMounted(() => {
  const column = edge.value.parentElement
  stack = column.closest("[data-test='v2-chat-area']")?.querySelector("[data-test='v2-dock-stack']")
  const box = () => column.querySelector("textarea")?.clientHeight || 0
  let lowest = Infinity
  sizes = new ResizeObserver(() => {
    const now = box()
    if (now) {
      lowest = Math.min(lowest, now)
      grown.value = now - lowest > GROWN
    }
    measureNow()
  })
  sizes.observe(column)
  const follow = () => {
    for (const part of stack.children) sizes.observe(part)
    measureSoon()
  }
  if (stack) {
    follow()
    parts = new MutationObserver(follow)
    parts.observe(stack, { childList: true })
  }
  // An open window moves the composer to the left without a change of its size.
  column.addEventListener("transitionend", measureSoon)
  measure()
})
watch(
  () => props.transcript,
  (view, _, onCleanup) => {
    if (!view) return
    fresh = true
    const changes = new MutationObserver(measureSoon)
    const resized = new ResizeObserver(measureNow)
    changes.observe(view, { childList: true, characterData: true, subtree: true })
    resized.observe(view)
    resized.observe(view.firstElementChild)
    view.addEventListener("scroll", measureSoon, { passive: true })
    // Before it is drawn, and before the view goes to the end.
    measure()
    onCleanup(() => {
      changes.disconnect()
      resized.disconnect()
      view.removeEventListener("scroll", measureSoon)
      told?.style.removeProperty(ROOM)
      told = null
      kept = 0
    })
  },
  { immediate: true, flush: "post" },
)
onBeforeUnmount(() => {
  sizes?.disconnect()
  parts?.disconnect()
  cancelAnimationFrame(frame)
})
</script>

<style scoped>
.edge-figure {
  position: absolute;
  z-index: 5;
  right: 0;
  bottom: 100%;
  left: 0;
  overflow: hidden;
  pointer-events: none;
}
.edge-figure :deep(*) {
  pointer-events: none;
}
.edge-figure__seat {
  position: absolute;
  bottom: 0;
  transition:
    transform 0.22s cubic-bezier(0.3, 1.3, 0.5, 1),
    right 0.18s ease;
}
.edge-figure__seat.is-down {
  transform: translateY(140%);
}
.edge-figure__helpers {
  position: absolute;
  bottom: 8px;
}
@media (prefers-reduced-motion: reduce) {
  .edge-figure__seat {
    transition: none;
  }
}
</style>
