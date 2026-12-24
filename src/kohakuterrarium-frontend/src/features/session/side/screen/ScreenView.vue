<template>
  <div class="relative flex-1 min-h-0 flex items-center max-md:items-start justify-center p-2 bg-[var(--kg-code)]">
    <img ref="imgEl" :src="picture" :width="size[0]" :height="size[1]" alt="" draggable="false" class="max-w-full max-h-full w-auto h-auto select-none rounded-sm" :class="[usable && 'touch-none', held ? 'ring-2 ring-amber' : 'ring-1 ring-warm-300 dark:ring-warm-700']" data-test="screen-picture" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up" @wheel="wheel" @contextmenu="usable && $event.preventDefault()" />
    <!-- Takes the keys, the text of input methods and what is pasted. -->
    <textarea ref="keysEl" class="absolute left-2 bottom-2 w-px h-px opacity-0 resize-none" autocapitalize="off" autocomplete="off" spellcheck="false" :aria-label="label" data-test="screen-keys" @keydown="keydown" @keyup.stop @beforeinput="beforeInput" @input="input" @compositionend="typed" @paste="paste" />
    <slot />
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref } from "vue"

import { buttonOf, isPaste, keyStep, pointAt, wheelNotches } from "@/features/session/side/screen/screenInput"

/**
 * The picture of a creature's screen; while it is `usable`, mouse and keyboard on it are sent
 * as steps. A pointer that only passes over is sent once the picture was clicked. `held`: the
 * user has mouse and keyboard now. The slot lies over the picture.
 */
const props = defineProps({
  picture: { type: String, required: true },
  size: { type: Array, required: true },
  usable: { type: Boolean, default: false },
  held: { type: Boolean, default: false },
  label: { type: String, default: "" },
})
const emit = defineEmits(["step"])

const MOVE_MS = 40
const MAC = /Mac|iPhone|iPad/.test(navigator.platform || "")

const imgEl = ref(null)
const keysEl = ref(null)
const notches = wheelNotches()
let waiting = null
let timer = 0
let pressed = false

const send = (step) => props.usable && emit("step", step)
const at = (event) => pointAt(event, imgEl.value.getBoundingClientRect(), props.size)

function flush() {
  clearTimeout(timer)
  timer = 0
  if (waiting) send({ do: "move", ...waiting })
  waiting = null
}

function move(event) {
  if (!props.usable || !(pressed || props.held || document.activeElement === keysEl.value)) return
  waiting = at(event)
  timer ||= setTimeout(flush, MOVE_MS)
}

function down(event) {
  if (!props.usable) return
  event.preventDefault()
  event.currentTarget.setPointerCapture?.(event.pointerId)
  // On a touch screen this would open the keyboard at every tap.
  if (event.pointerType !== "touch") focus()
  waiting = null
  flush()
  pressed = true
  send({ do: "down", ...at(event), button: buttonOf(event) })
}

function up(event) {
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

onBeforeUnmount(() => clearTimeout(timer))
defineExpose({ focus })
</script>
