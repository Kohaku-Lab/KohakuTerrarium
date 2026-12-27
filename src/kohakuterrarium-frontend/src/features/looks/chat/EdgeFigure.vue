<template>
  <div ref="edge" class="edge-figure" :class="{ 'is-carried': carried, 'is-put': !slides, 'is-still': !looksMove }" :style="{ ...ground, height: `${px * TALLEST}px` }" aria-hidden="true" data-test="edge-figure" :data-up="up">
    <span class="edge-figure__seat" :class="{ 'is-down': !up }" :style="{ left: `${x}px`, width: `${px}px`, height: `${px}px`, rotate: lean ? `${lean}deg` : null }">
      <ActingFigure ref="figure" :look="look" :situation="situation" :stopped="stopped" :holds="holds" :rests="!up" :size="px" :free="MARGIN" @greeted="$emit('greeted')" />
    </span>
    <HelperAnimals v-if="up && animals" class="edge-figure__helpers" :style="animalsLeft ? { right: `${wide - x + BESIDE}px` } : { left: `${x + px + BESIDE}px` }" :subagents="helpers.subagents" :commands="helpers.commands" :height="animals" />
    <GraphContextMenu v-if="menu" :x="menu.x" :y="menu.y" :items="entries" @pick="pick" @close="menu = null" />
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import GraphContextMenu from "@/design/menu/GraphContextMenu.vue"
import ActingFigure from "@/features/looks/figure/ActingFigure.vue"
import { behind } from "@/features/looks/chat/behind"
import { useFigureDrag } from "@/features/looks/chat/figureDrag"
import { useFigureMenu } from "@/features/looks/chat/figureMenu"
import { MARGIN, groundOf } from "@/features/looks/chat/ground"
import HelperAnimals from "@/features/looks/helpers/HelperAnimals.vue"
import { PHONE_PX, chatPlace, chatSize, looksAnimated, looksMove } from "@/features/looks/store/shown"
import { useTilt } from "@/features/looks/play/tilt"
import { rowHeight, rowWidth } from "@/features/looks/helpers/animals"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The creature of a conversation leaning on the upper edge of what lies below
 * the transcript, at the right end, with its helpers beside it. The pointer
 * goes through all of them; a right click or a long press on her offers another look, a still picture and to have no figure in the chats.
 * She can be carried aside, also beside the composer (`ground.js`), and stays there in every chat of this device.
 * The conversation ends above her where she stands under it. She stands left of the dock
 * and of its open window, and goes below the edge while there is no room beside them, the
 * reader is further up, a panel on the composer covers her, a greeting reaches behind her or the
 * conversation is too low for her, as above a keyboard. In a low chat she is smaller, down to her size on a phone.
 */
const props = defineProps({
  look: { type: Object, required: true },
  situation: { type: String, required: true },
  stopped: { type: Boolean, default: false },
  holds: { type: String, default: "" },
  helpers: { type: Object, required: true },
  size: { type: Number, required: true },
  // How much larger the text size of the chat makes a px.
  letters: { type: Number, default: 1 },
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
// `carried`: the user has taken her, which is no gesture on the conversation.
const emit = defineEmits(["greeted", "change", "carried"])
const { t } = useI18n()

// The height of the largest loop, in sizes of the leaning picture.
const TALLEST = 1.4
// The part of a conversation's height that she may take from its lines.
const SHARE = 2 / 3
// The air around her that lines keep free, in the same sizes.
const AIR = 0.05
const BESIDE = 12
// She gets smaller in steps of this, on the page as it is without the text size of the chat.
const SMALLER = 20
// What a message box with four lines takes of the chat's height, in the same px.
const BOX = 220
const ROOM = "--kt-figure-room"
// A line behind her for longer than this was brought there by the reader.
const STAYS_MS = 200
// How long the page says how she comes back.
const HIDDEN_MS = 8000

const edge = ref(null)
// Her size as she stands there now, without the text size of the chat and as a px of it.
const stands = ref(props.size * props.letters)
const px = computed(() => stands.value / props.letters)
const covers = ref(false)
const squeezed = ref(false)
const low = ref(false)
const under = ref(false)
// What she stands on, as a style; its width, her left end on it, and whether it is beside the composer.
const ground = ref({})
const wide = ref(Infinity)
const x = ref(0)
// What is free on each side of her.
const free = ref({ before: 0, after: 0 })
const beside = ref(false)
// While she is carried: where she was taken, and where she is now.
const carried = ref(null)
// Whether she slides to a new place; to her first one and to the other side she goes at once.
const slides = ref(false)
let still = 0
function goAtOnce() {
  slides.value = false
  cancelAnimationFrame(still)
  still = requestAnimationFrame(() => (still = requestAnimationFrame(() => (slides.value = true))))
}
goAtOnce()
const helping = computed(() => ({ subagents: props.helpers.subagents.length, commands: props.helpers.commands.length }))
const animalsLeft = computed(() => free.value.before >= free.value.after)
const animals = computed(() => rowHeight(helping.value, Math.round(px.value * 0.36), Math.max(free.value.before, free.value.after) - BESIDE))
const animalsWide = computed(() => (animals.value ? rowWidth(helping.value, animals.value) : 0))
const further = ref(false)
// Whether the last line is in view and none is behind her, also for a reader a little further up.
const clear = ref(false)
const hasRoom = computed(() => !squeezed.value && !under.value && (beside.value || ((!further.value || clear.value) && !covers.value && !low.value)))
const up = computed(() => !!carried.value || hasRoom.value)
// In the app of a phone she feels how it is held.
const lean = useTilt(() => up.value && !carried.value)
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
const entries = computed(() => [...(props.changes ? [{ id: "look", label: t("looks.change"), icon: "i-carbon-color-palette" }] : []), { id: "left", label: t("looks.left"), icon: "i-carbon-arrow-left" }, { id: "right", label: t("looks.right"), icon: "i-carbon-arrow-right" }, ...(chatPlace.value === null ? [] : [{ id: "back", label: t("looks.back"), icon: "i-carbon-reset" }]), { id: "moves", label: t(looksAnimated.value ? "looks.stand" : "looks.animate"), icon: looksAnimated.value ? "i-carbon-pause" : "i-carbon-play" }, { id: "hide", label: t("looks.hideHere"), icon: "i-carbon-view-off" }])
function pick(id) {
  menu.value = null
  if (id === "look") return emit("change")
  if (id === "back") return (chatPlace.value = null)
  if (id === "moves") return (looksAnimated.value = !looksAnimated.value)
  if (id === "left" || id === "right") return keepAt(standsAt + (id === "left" ? -px.value : px.value))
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
// Whether the lines of this conversation may be looked at: its first ones are drawn before that.
let looked = false
let first = 0
function lookOnceDrawn() {
  first ||= requestAnimationFrame(() => {
    first = requestAnimationFrame(() => {
      first = 0
      looked = true
      measure()
    })
  })
}
function measure() {
  frame = 0
  const view = props.transcript
  const list = view?.firstElementChild
  // What is not on the page measures zero: its conversation keeps the room for when it is seen again.
  if (!edge.value?.offsetWidth) return
  const { zoom, left, floor } = stand()
  under.value = props.covered && liesUnder(left, zoom)
  // The last line follows when she is let go.
  if (carried.value || (!list && !props.greeting)) return
  const size = px.value
  const her = left
  const side = size * AIR * zoom
  const tall = tallest()
  const boxes = [{ left: her - side, right: her + size * zoom + side, height: size * tall * zoom }]
  if (animalsWide.value) {
    const [from, to] = animalsLeft.value ? [her - (BESIDE + animalsWide.value) * zoom, her] : [her + size * zoom, her + (size + BESIDE + animalsWide.value) * zoom]
    boxes.push({ left: from, right: to, height: (animals.value + 12) * zoom })
  }
  low.value = !!list && boxes[0].height / zoom > view.clientHeight * SHARE
  if (!list) {
    const words = props.greeting.lastElementChild?.getBoundingClientRect().bottom
    return (covers.value = behind(props.greeting, boxes, floor, words) > 0)
  }
  const end = view.getBoundingClientRect().bottom - parseFloat(getComputedStyle(view).paddingBottom) * zoom
  const over = end - floor + boxes[0].height
  const room = low.value || beside.value ? 0 : Math.max(0, Math.ceil(over / zoom))
  if (room !== kept || list !== told) {
    list.style.setProperty(`${ROOM}-ease`, (room > kept || moved) && !fresh ? "0.3s" : "0s")
    list.style.setProperty(ROOM, `${room}px`)
    kept = room
    told = list
    fresh = false
  }
  moved = false

  const last = list.lastElementChild
  if (last && !looked) return lookOnceDrawn()
  const words = last?.getBoundingClientRect().bottom
  let deep = null
  const hidden = () => (deep ??= behind(list, boxes, floor, words))
  clear.value = !!last && words <= view.getBoundingClientRect().bottom && hidden() <= 2
  // With the reader further up she is down as soon as a line reaches her, whatever stands there then.
  if (props.reading || beside.value) return (covers.value = !!(since = 0))
  const covered = !!last && view.scrollHeight - view.scrollTop - view.clientHeight > 2 && hidden() > 2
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
watch([() => props.size, () => props.letters, () => props.greeting, () => props.reading, () => props.covered, x, animalsWide, chatPlace], measureSoon, { flush: "post" })

// Holds the dock and, while one is open, the window above it.
let stack = null
// Her left end in the chat, the width of the chat and how large a px of it is on the screen.
let standsAt = 0
let across = 0
let scale = 1
// Whether the user has just given her another place.
let moved = false
/** What she is high with the air above her, in her sizes. */
const tallest = () => Math.max(1, props.look.loops.work?.tall || 1) + AIR
/** Her size in a chat that is `height` high with its message box: the same whatever is written there, and how large. */
function sizeIn(height) {
  const whole = props.size * props.letters
  const most = ((height * props.letters - BOX) * SHARE) / tallest()
  const steps = Math.ceil(Math.max(0, Math.round(whole - most)) / SMALLER)
  return Math.max(Math.min(whole, PHONE_PX), whole - steps * SMALLER) / props.letters
}
/** Finds her place and puts what she stands on there; returns her left end and the floor on the screen. */
function stand() {
  const composer = edge.value.parentElement
  const chat = composer.closest(".kt-v2-chatcol") || composer
  const [box, all] = [composer.getBoundingClientRect(), chat.getBoundingClientRect()]
  // Rects are zoomed px under the UI zoom.
  const zoom = box.width / composer.offsetWidth || 1
  const inChat = ({ left, right, top, bottom }) => ({ left: (left - all.left) / zoom, right: (right - all.left) / zoom, top: (top - all.top) / zoom, bottom: (bottom - all.top) / zoom })
  const own = inChat(box)
  across = all.width / zoom
  scale = zoom
  // A hand takes her past what lies on the composer.
  const inWay = (part) => !carried.value || part.left >= own.right || part.right <= own.left
  const parts = [...(stack?.children || [])]
    .filter((part) => part.offsetWidth)
    .map((part) => ({ ...inChat(part.getBoundingClientRect()), dock: part.dataset.test === "v2-dock-slot" }))
    .filter(inWay)
  const placed = (size) => {
    const at = carried.value ? carried.value.at : chatPlace.value === null ? null : chatPlace.value * (across - size)
    return groundOf({ width: across, height: all.height / zoom, left: own.left, right: own.right, top: own.top, size, tall: size * TALLEST, parts }, at)
  }
  let spot = placed(props.size)
  // Beside the composer she takes no lines from the conversation.
  const size = spot.beside ? props.size : sizeIn(all.height / zoom)
  if (size !== props.size) spot = placed(size)
  stands.value = size * props.letters
  const inPx = (value) => `${Math.round(value * 10) / 10}px`
  const style = { left: inPx(spot.from - own.left), width: inPx(spot.to - spot.from), bottom: `calc(100% - ${inPx(spot.floor - own.top)})` }
  if (Object.entries(style).some(([name, value]) => ground.value[name] !== value)) ground.value = style
  wide.value = spot.to - spot.from
  x.value = spot.x - spot.from
  if (free.value.before !== spot.before || free.value.after !== spot.after) free.value = { before: spot.before, after: spot.after }
  if (beside.value !== spot.beside) goAtOnce()
  beside.value = spot.beside
  squeezed.value = spot.squeezed
  standsAt = spot.x
  return { zoom, left: all.left + spot.x * zoom, floor: all.top + spot.floor * zoom }
}

/** Whether the panel on the composer reaches over her place, `left` on the screen. */
function liesUnder(left, zoom) {
  const panel = edge.value.parentElement.querySelector("[data-over-composer]")?.getBoundingClientRect()
  return !!panel && !beside.value && panel.right > left && panel.left < left + px.value * zoom
}

/** Keeps her left end at `left` in the chat, in every chat of this device. */
function keepAt(left) {
  moved = true
  chatPlace.value = Math.max(0, Math.min(1, left / Math.max(1, across - px.value)))
}
const stopCarrying = useFigureDrag({
  meets: (at) => up.value && !!figure.value?.meets(at),
  grip: () => edge.value,
  start(from) {
    emit("carried")
    carried.value = { from, was: standsAt, at: standsAt }
  },
  move(to) {
    const { from, was } = carried.value
    carried.value = { from, was, at: was + (to - from) / scale }
    measureNow()
  },
  end(taken) {
    const { at } = carried.value
    carried.value = null
    if (taken) keepAt(at)
    measureNow()
  },
})
watch(menu, (open) => open && stopCarrying())

let sizes = null
let parts = null
onMounted(() => {
  const column = edge.value.parentElement
  stack = column.closest("[data-test='v2-chat-area']")?.querySelector("[data-test='v2-dock-stack']")
  sizes = new ResizeObserver(measureNow)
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
    looked = false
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
      cancelAnimationFrame(first)
      first = 0
    })
  },
  { immediate: true, flush: "post" },
)
onBeforeUnmount(() => {
  sizes?.disconnect()
  parts?.disconnect()
  cancelAnimationFrame(frame)
  cancelAnimationFrame(first)
  cancelAnimationFrame(still)
})
</script>

<style scoped>
.edge-figure {
  position: absolute;
  z-index: 5;
  bottom: 100%;
  left: 0;
  width: 100%;
  overflow: hidden;
  pointer-events: none;
}
.edge-figure.is-carried {
  cursor: grabbing;
}
.edge-figure.is-carried .edge-figure__seat {
  transition: none;
}
.edge-figure.is-put .edge-figure__seat {
  transition-property: transform;
}
.edge-figure :deep(*) {
  pointer-events: none;
}
.edge-figure__seat {
  position: absolute;
  bottom: 0;
  transition:
    transform 0.22s cubic-bezier(0.3, 1.3, 0.5, 1),
    left 0.18s ease;
}
.edge-figure__seat.is-down {
  transform: translateY(140%);
}
.edge-figure__helpers {
  position: absolute;
  bottom: 8px;
}
.edge-figure.is-still .edge-figure__seat {
  transition: none;
}
</style>
