<template>
  <span ref="root" class="acting" :style="{ width: `${size}px`, height: `${size}px` }" :data-playing="playing" aria-hidden="true">
    <span ref="box" class="acting__box">
      <img ref="still" :src="look.files.still || undefined" alt="" draggable="false" />
      <canvas ref="sheet" class="acting__sheet" />
    </span>
  </span>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue"

import { onClock } from "@/features/looks/figure/clock"
import { watchInView } from "@/features/looks/figure/inView"
import { looksMove } from "@/features/looks/store/shown"
import { createTempo } from "@/features/looks/play/tempo"

/** A figure that acts what happens to the creature it stands for, at the pace of `tempo.js`. */
const props = defineProps({
  // One of the catalog.
  look: { type: Object, required: true },
  // A word of `situationOf`.
  situation: { type: String, default: "idle" },
  size: { type: Number, default: 112 },
  // Out of sight for a while: what it plays goes on where it was.
  rests: { type: Boolean, default: false },
  // What `createStage` returns, where many figures stand together.
  stage: { type: Object, default: null },
})

const root = ref(null)
const box = ref(null)
const still = ref(null)
const sheet = ref(null)
const visible = ref(false)
const playing = ref("")
const me = Symbol("figure")
const here = new Map()

/** Whether the picture of a loop is here; asking for it fetches it. */
function ready(name) {
  if (!here.has(name)) {
    const address = props.look.files[name]
    if (!address) return false
    here.set(name, false)
    const image = new Image()
    image.src = address
    image.decode().then(
      () => here.set(name, image),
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
  const frame = { width: image.width / columns, height: image.height / Math.ceil(ms.length / columns) }
  const sharp = Math.min(1, (sheet.value.getBoundingClientRect().width * devicePixelRatio) / frame.width)
  sheet.value.width = Math.ceil(frame.width * sharp)
  sheet.value.height = Math.ceil(frame.height * sharp)
  return frame
}

let shown = -1
let frame = null
function draw(now) {
  tempo.want(props.situation, now)
  const at = tempo.at(now)
  const name = at?.action || ""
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
  shown = at.frame
  const { width, height } = sheet.value
  const paper = sheet.value.getContext("2d")
  paper.imageSmoothingQuality = "high"
  paper.clearRect(0, 0, width, height)
  paper.drawImage(here.get(name), (shown % loop.columns) * frame.width, Math.floor(shown / loop.columns) * frame.height, frame.width, frame.height, 0, 0, width, height)
}

function rest() {
  props.stage?.leave(me)
  playing.value = ""
  if (still.value) still.value.style.visibility = ""
  if (sheet.value) sheet.value.style.visibility = ""
}

watch(
  () => props.look,
  (look) => {
    here.clear()
    const { stage } = props
    tempo = createTempo(look.loops, stage ? { ready, may: (name) => stage.may(me, name === "wait"), done: () => stage.leave(me) } : { ready })
  },
  { immediate: true },
)
watch(
  () => visible.value && looksMove.value && !props.rests,
  (moves, _, onCleanup) => (moves ? onCleanup(onClock(draw)) : rest()),
  { immediate: true },
)

let leave = () => {}
onMounted(() => (leave = watchInView(root.value, (seen) => (visible.value = seen))))
onBeforeUnmount(() => {
  leave()
  props.stage?.leave(me)
})
</script>

<style scoped>
.acting {
  display: inline-block;
  flex: none;
  user-select: none;
}
.acting__box {
  position: relative;
  display: block;
  width: 100%;
  height: 100%;
  transform-origin: 50% 100%;
}
.acting__box > * {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
/* A loop is drawn so large that the head keeps its size, on the same edge. */
.acting__box > .acting__sheet {
  inset: auto auto 0 50%;
  transform: translateX(-50%);
  visibility: hidden;
}
</style>
