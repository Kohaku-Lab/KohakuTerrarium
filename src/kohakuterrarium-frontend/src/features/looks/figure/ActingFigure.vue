<template>
  <span ref="root" class="acting" :style="{ width: `${size}px`, height: `${size}px` }" :data-playing="playing" :data-move="move" aria-hidden="true">
    <span ref="box" class="acting__box">
      <img ref="still" :src="(comes && look.files.still) || undefined" alt="" draggable="false" data-kt-decor />
      <canvas ref="sheet" class="acting__sheet" />
    </span>
  </span>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowReactive, watch } from "vue"

import { onClock, stir } from "@/features/looks/figure/clock"
import { watchInView } from "@/features/looks/figure/inView"
import { followPointer, pointer } from "@/features/looks/figure/pointer"
import { inBox, touches } from "@/features/looks/figure/shape"
import { looksMove } from "@/features/looks/store/shown"
import { onReturn } from "@/features/looks/play/away"
import { breathOf, natureOf } from "@/features/looks/play/nature"
import { createTempo } from "@/features/looks/play/tempo"
import { createVisit } from "@/features/looks/play/visit"
import { lineIsFree, lineIsSlow } from "@/platform/api/lineUse"

/**
 * A figure that acts what happens to the creature it stands for, at the pace of `tempo.js`.
 * An idle one answers the pointer, which goes through it.
 */
const props = defineProps({
  // One of the catalog.
  look: { type: Object, required: true },
  // A word of `situationOf`.
  situation: { type: String, default: "idle" },
  // Whether the user stopped its last work.
  stopped: { type: Boolean, default: false },
  // The act its creature has chosen for the time in which nothing happens.
  holds: { type: String, default: "" },
  size: { type: Number, default: 112 },
  // The px free to the right of her, for an act that is wider than she is.
  free: { type: Number, default: Infinity },
  // Out of sight for a while: what it plays goes on where it was.
  rests: { type: Boolean, default: false },
  // What `createStage` returns, where many figures stand together.
  stage: { type: Object, default: null },
})

const emit = defineEmits([
  // The pointer has stayed on her, a tap has met her, or the user is back after a while.
  "greeted",
  // The pointer has moved outside of her box, or she no longer looks where it is.
  "away",
])

const root = ref(null)
const box = ref(null)
const still = ref(null)
const sheet = ref(null)
const visible = ref(false)
const playing = ref("")
const move = ref("")
const me = Symbol("figure")
const here = new Map()
// The loops whose pictures have no address yet.
const awaited = shallowReactive(new Set())

// On a slow line her pictures leave the way to the words beside her.
const comes = ref(!lineIsSlow())
if (!comes.value) void lineIsFree().then(() => (comes.value = true))

/** Whether the picture of a loop is here; asking for it fetches it. */
function ready(name) {
  if (!comes.value) return false
  if (!here.has(name)) {
    const address = props.look.files[name]
    if (!address) {
      awaited.add(name)
      return false
    }
    awaited.delete(name)
    here.set(name, false)
    const image = new Image()
    image.src = address
    image.decode().then(
      () => {
        here.set(name, image)
        stir(draw)
      },
      () => here.delete(name),
    )
  }
  return !!here.get(name)
}

let tempo = null
const POP = [{ transform: "scale(1.07, 0.88)" }, { transform: "scale(0.96, 1.05)", offset: 0.55 }, { transform: "none" }]

/** Makes the sheet as large as a frame of `name`, with a pixel for each one of the screen. */
function fit({ width, height, columns, ms }, image) {
  const { style } = sheet.value
  style.width = `${width * 100}%`
  style.height = `${height * 100}%`
  const over = ms.length === 1 ? ((width - 1) / 2) * props.size - props.free : 0
  style.left = over > 0 ? `calc(50% - ${over}px)` : ""
  const frame = { width: image.width / columns, height: image.height / Math.ceil(ms.length / columns) }
  const sharp = Math.min(1, (sheet.value.getBoundingClientRect().width * devicePixelRatio) / frame.width)
  const [across, up] = [frame.width, frame.height].map((px) => Math.ceil(px * sharp))
  if (sheet.value.width !== across) sheet.value.width = across
  if (sheet.value.height !== up) sheet.value.height = up
  return frame
}

let shown = -1
let frame = null
let pose = ""
/** Whether `at` lies on what is drawn of her now. */
function meets(at) {
  if (!playing.value) return touches(still.value, at, still.value, { x: 0, y: 0, width: still.value.naturalWidth, height: still.value.naturalHeight })
  const image = here.get(playing.value)
  return !!image && touches(sheet.value, at, image, partOf(shown))
}
const partOf = (at) => {
  const { columns } = props.look.loops[playing.value]
  return { x: (at % columns) * frame.width, y: Math.floor(at / columns) * frame.height, ...frame }
}
const visit = createVisit()
const acts = computed(() => visible.value && looksMove.value && !props.rests)
function greet() {
  tempo.greet(performance.now())
  stir(draw)
  emit("greeted")
}
/** Looks whether the pointer has come to her. */
function watchPointer(now) {
  const { at, held, moves } = pointer
  if (!visit.open(moves)) return
  const near = !!at && inBox(root.value, at)
  if (!near) emit("away")
  if (visit.look(now, moves, near, () => !!at && !held && meets(at))) greet()
}

/** Draws what is due at `now`, and says when to look again. */
function draw(now) {
  tempo.hold(props.holds)
  tempo.want(props.situation, now, { done: !props.stopped })
  watchPointer(now)
  show(tempo.at(now))
  return visit.open(pointer.moves) ? now : tempo.next(now)
}

function show(at) {
  const name = at?.action || ""
  move.value = at?.move || ""
  if (pose !== (at?.pose || "")) box.value.style.transform = pose = at?.pose || ""
  const loop = props.look.loops[name]
  if (name !== playing.value) {
    playing.value = name
    shown = -1
    if (name) frame = fit(loop, here.get(name))
    box.value.animate?.(POP, { duration: 150, easing: "ease-out" })
    still.value.style.visibility = name ? "hidden" : ""
    sheet.value.style.visibility = name ? "visible" : ""
  }
  if (!name || at.frame === shown) return
  // Its place may have another size by now.
  if (at.frame < shown) frame = fit(loop, here.get(name))
  shown = at.frame
  const { width, height } = sheet.value
  const paper = sheet.value.getContext("2d")
  paper.imageSmoothingQuality = "high"
  paper.clearRect(0, 0, width, height)
  const part = partOf(shown)
  paper.drawImage(here.get(name), part.x, part.y, part.width, part.height, 0, 0, width, height)
}

function rest() {
  props.stage?.leave(me)
  emit("away")
  playing.value = move.value = ""
  if (box.value) box.value.style.transform = pose = ""
  if (still.value) still.value.style.visibility = ""
  if (sheet.value) sheet.value.style.visibility = ""
}

watch(
  () => props.look,
  (look) => {
    here.clear()
    awaited.clear()
    const { stage } = props
    const places = stage && { may: (name, greeted) => stage.may(me, greeted || ["wait", "call"].includes(name)), done: () => stage.leave(me) }
    // What a user has drawn for work means work.
    const answers = look.id?.startsWith("own-") && { greets: ["idle"] }
    tempo = createTempo(look.loops, { acts: look.acts, nature: natureOf(look.id), breath: breathOf(look.id), ready, ...places, ...answers })
    stir(draw)
  },
  { immediate: true },
)
watch([() => props.situation, () => props.holds, () => [...awaited].filter((name) => props.look.files[name]).length], () => stir(draw))
watch(acts, (moves, _, onCleanup) => (moves ? onCleanup(onClock(draw)) : rest()), { immediate: true })

function welcome() {
  if (!acts.value) return
  tempo.welcome(performance.now())
  stir(draw)
  emit("greeted")
}
const leaves = [followPointer((at) => acts.value && meets(at) && greet()), onReturn(welcome)]
onMounted(() => leaves.push(watchInView(root.value, (seen) => (visible.value = seen))))
onBeforeUnmount(() => {
  for (const leave of leaves) leave()
  props.stage?.leave(me)
})

defineExpose({
  /** Whether a point of the page lies in the box of a figure that looks where the pointer is. */
  holds: (at) => acts.value && inBox(root.value, at),
  /** Whether a point of the page lies on what is drawn of her. */
  meets,
})
</script>

<style scoped>
.acting {
  display: inline-block;
  /* What sinks goes behind the edge she leans on. */
  clip-path: inset(-100% -100% 0);
  flex: none;
  user-select: none;
}
.acting__box {
  position: relative;
  display: block;
  width: 100%;
  height: 100%;
  transform-origin: 50% 100%;
  will-change: transform;
}
.acting__box > * {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
/* Without an address yet the browser would draw a broken picture. */
.acting__box > img:not([src]) {
  display: none;
}
/* A loop is drawn so large that the head keeps its size, on the same edge. */
.acting__box > .acting__sheet {
  inset: auto auto 0 50%;
  transform: translateX(-50%);
  visibility: hidden;
}
</style>
