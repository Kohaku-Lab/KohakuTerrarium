<template>
  <div ref="roomEl" class="relative flex-1 min-h-0 flex flex-col items-center p-2 bg-[var(--kg-code)]">
    <canvas ref="imgEl" class="shrink-0 select-none rounded-sm" :style="{ width: `${drawn[0]}px`, height: `${drawn[1]}px` }" :class="[usable && 'touch-none', held ? 'ring-2 ring-amber' : 'ring-1 ring-warm-300 dark:ring-warm-700']" data-test="screen-picture" :data-kt-picture="usable ? null : 'screen'" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="cancel" @wheel="wheel" @contextmenu="usable && $event.preventDefault()" />
    <div v-if="$slots.below" ref="belowEl" class="w-full shrink-0 px-1"><slot name="below" /></div>
    <!-- Takes the keys, the text of input methods and what is pasted. -->
    <textarea ref="keysEl" class="absolute left-2 bottom-2 w-px h-px opacity-0 resize-none" autocapitalize="off" autocomplete="off" spellcheck="false" :aria-label="label" data-test="screen-keys" @keydown="keydown" @keyup.stop @beforeinput="beforeInput" @input="input" @compositionend="typed" @paste="paste" />
    <slot />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { buttonOf, isPaste, keyStep, pointAt, wheelNotches } from "@/features/session/side/screen/screenInput"

/**
 * The picture of a creature's screen; while it is `usable`, mouse and keyboard on it are sent
 * as steps. A pointer that only passes over is sent once the picture was clicked. A finger taps to
 * click, moves to scroll, and drags after it was held still for a moment; on a screen that
 * `swipes`, such as a phone, it is a finger there too. `held`: the
 * user has mouse and keyboard now. The slot lies over the picture, the slot `below` stands
 * under it.
 */
const props = defineProps({
  // Holds the ref with the picture, so that a new one draws and renders nothing else.
  live: { type: Object, required: true },
  size: { type: Array, required: true },
  usable: { type: Boolean, default: false },
  held: { type: Boolean, default: false },
  swipes: { type: Boolean, default: false },
  label: { type: String, default: "" },
})
const emit = defineEmits(["step", "fit"])

const MOVE_MS = 16
/** A finger that stays for so long presses the mouse button; one that moves so far before scrolls. */
const HOLD_MS = 450
const SLOP = 8
const PADDING = 16
/** A picture this much smaller than the screen is not worth the loss. */
const NEARLY = 0.9
const MAC = /Mac|iPhone|iPad/.test(navigator.platform || "")

const roomEl = ref(null)
const imgEl = ref(null)
const belowEl = ref(null)
const room = ref([0, 0])
/** The size it is drawn in: all of the screen within the room, never larger than it is. */
const drawn = computed(() => {
  const [width, height] = props.size
  const share = room.value[0] ? Math.min(1, room.value[0] / width, room.value[1] / height) : 1
  return [Math.max(1, Math.round(width * share)), Math.max(1, Math.round(height * share))]
})
let sizes = null
let count = 0

function draw(bitmap) {
  const el = imgEl.value
  if (!bitmap || !el) return
  if (el.width !== bitmap.width) el.width = bitmap.width
  if (el.height !== bitmap.height) el.height = bitmap.height
  el.getContext("2d")?.drawImage(bitmap, 0, 0)
  el.dataset.shown = String(++count)
}

function measure() {
  const el = roomEl.value
  room.value = [Math.max(0, el.clientWidth - PADDING), Math.max(0, el.clientHeight - PADDING - (belowEl.value?.offsetHeight || 0))]
}

onMounted(() => {
  measure()
  sizes = new ResizeObserver(measure)
  sizes.observe(roomEl.value)
  if (belowEl.value) sizes.observe(belowEl.value)
  watch(props.live.picture, draw, { immediate: true, flush: "sync" })
  watch(
    [drawn, () => props.size],
    ([[width]]) => {
      const share = (width * (window.devicePixelRatio || 1)) / props.size[0]
      emit("fit", share >= NEARLY ? null : props.size.map((side) => Math.round(side * share)))
    },
    { immediate: true },
  )
})

const keysEl = ref(null)
const notches = wheelNotches()
let waiting = null
let timer = 0
let pressed = false
let finger = null

const send = (step) => props.usable && emit("step", step)
const at = (event) => pointAt(event, imgEl.value.getBoundingClientRect(), props.size)

function flush() {
  clearTimeout(timer)
  timer = 0
  if (waiting) send({ do: "move", ...waiting })
  waiting = null
}

function move(event) {
  if (finger && finger.id !== event.pointerId) return
  if (finger && !pressed) return fingerMoves(event)
  if (!props.usable || !(pressed || props.held || document.activeElement === keysEl.value)) return
  waiting = at(event)
  timer ||= setTimeout(flush, MOVE_MS)
}

function down(event) {
  if (!props.usable) return
  event.preventDefault()
  event.currentTarget.setPointerCapture?.(event.pointerId)
  const touch = event.pointerType === "touch"
  if (touch && !props.swipes) return fingerDown(event)
  if (!touch) focus()
  press(at(event), buttonOf(event))
}

function press(point, button) {
  waiting = null
  flush()
  pressed = true
  send({ do: "down", ...point, button })
}

function fingerDown(event) {
  if (finger) return
  const { pointerId: id, clientX: x, clientY: y } = event
  const from = at(event)
  finger = { id, x, y, from, wheel: null }
  finger.timer = setTimeout(() => press(from, "left"), HOLD_MS)
}

function fingerMoves({ clientX: x, clientY: y }) {
  if (!finger.wheel) {
    if (Math.hypot(x - finger.x, y - finger.y) < SLOP) return
    clearTimeout(finger.timer)
    finger.wheel = wheelNotches()
  }
  const larger = props.size[0] / drawn.value[0]
  const turned = finger.wheel.add({ deltaX: (finger.x - x) * larger, deltaY: (finger.y - y) * larger, deltaMode: 0 })
  Object.assign(finger, { x, y })
  if (turned) send({ do: "scroll", ...finger.from, ...turned })
}

function fingerUp(tapped) {
  const { timer, wheel, from } = finger
  clearTimeout(timer)
  finger = null
  if (pressed || wheel || !tapped) return
  press(from, "left")
  pressed = false
  send({ do: "up", ...from, button: "left" })
}

function cancel(event) {
  if (finger?.id === event.pointerId) fingerUp(false)
  up(event)
}

function up(event) {
  if (finger) {
    if (finger.id !== event.pointerId) return
    fingerUp(true)
  }
  if (!pressed) return
  pressed = false
  flush()
  send({ do: "up", ...at(event), button: buttonOf(event) })
}

function wheel(event) {
  if (!props.usable) return
  event.preventDefault()
  const turned = notches.add(event)
  if (turned) send({ do: "scroll", ...at(event), ...turned })
}

function keydown(event) {
  event.stopPropagation()
  if (isPaste(event)) return
  const step = keyStep(event, { mac: MAC })
  if (!step) return
  event.preventDefault()
  send(step)
}

/** The backspace of a touch keyboard, which has no key press of its own. */
function beforeInput(event) {
  if (event.inputType !== "deleteContentBackward" || event.isComposing) return
  event.preventDefault()
  send({ do: "key", keys: "backspace" })
}

function input(event) {
  if (!event.isComposing) typed()
}

function typed() {
  const text = keysEl.value.value
  keysEl.value.value = ""
  if (text) send({ do: "type", text })
}

function paste(event) {
  event.preventDefault()
  const text = event.clipboardData?.getData("text/plain")
  if (text) send({ do: "type", text })
}

const focus = () => keysEl.value?.focus({ preventScroll: true })

onBeforeUnmount(() => {
  clearTimeout(timer)
  clearTimeout(finger?.timer)
  sizes?.disconnect()
})
defineExpose({ focus })
</script>
