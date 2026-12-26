<template>
  <div ref="roomEl" class="relative flex-1 min-h-0 flex flex-col items-center p-2 overflow-hidden bg-[var(--kg-code)]">
    <canvas ref="imgEl" class="shrink-0 select-none rounded-sm" :style="{ width: `${drawn[0]}px`, height: `${drawn[1]}px`, transform: lifted ? `translateY(${-lifted}px)` : null }" :class="[usable && 'touch-none', held ? 'ring-2 ring-amber' : 'ring-1 ring-warm-300 dark:ring-warm-700']" :tabindex="usable ? 0 : null" :role="usable ? 'button' : 'img'" :aria-label="usable ? `${name}. ${t('keys.takes')}` : name" data-region-start data-test="screen-picture" :data-kt-picture="usable ? null : 'screen'" @keydown.self="usable && onFrameKey($event)" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up" @wheel="wheel" @contextmenu="usable && $event.preventDefault()" />
    <div v-if="$slots.below" ref="belowEl" class="w-full shrink-0 px-1"><slot name="below" /></div>
    <!-- Takes the keys, the text of input methods and what is pasted. -->
    <textarea ref="keysEl" tabindex="-1" data-takes-keys class="absolute left-2 bottom-2 w-px h-px opacity-0 resize-none" autocapitalize="off" autocomplete="off" spellcheck="false" :aria-label="label" data-test="screen-keys" @keydown="keydown" @keyup.stop @beforeinput="beforeInput" @input="input" @compositionend="typed" @paste="paste" @focus="typing = true" @blur="typing = false" />
    <p v-if="told" class="kt-v2-float kt-v2-edge absolute bottom-3 left-1/2 -translate-x-1/2 m-0 px-3 py-1.5 rounded-lg border shadow-md kt-text-caption text-warm-700 dark:text-warm-200" role="status" data-test="screen-told">{{ t("keys.hasThem") }}</p>
    <slot />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { holdPointer } from "@/design/dom/holdPointer"
import { fingerInput } from "@/features/screen/fingerInput"
import { buttonOf, isPaste, keyStep, pointAt, wheelNotches } from "@/features/screen/screenInput"
import { pageZoom } from "@/platform/device/pageZoom"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"
import { useI18n } from "@/platform/i18n/i18n"
import { useTakesKeys } from "@/platform/keyboard/keys/useTakesKeys"

/**
 * The picture of a creature's screen; while it is `usable`, mouse and keyboard on it are sent
 * as steps. A pointer that only passes over is sent once the picture was clicked. `held`: the
 * user has mouse and keyboard now. `touched`: the screen is itself one for fingers, such as a
 * phone, and gets each touch as it is. The slot lies over the picture, the slot `below` stands under it.
 * Above the keyboard of a tablet or phone the picture keeps its size and shows the place that
 * was pressed last; `typing` tells while that keyboard types into the picture.
 */
const props = defineProps({
  // Holds the ref with the picture, so that a new one draws and renders nothing else.
  live: { type: Object, required: true },
  size: { type: Array, required: true },
  usable: { type: Boolean, default: false },
  held: { type: Boolean, default: false },
  touched: { type: Boolean, default: false },
  /** What the picture shows, and what its keyboard field is called. */
  name: { type: String, default: "" },
  label: { type: String, default: "" },
})
const emit = defineEmits(["step", "fit", "typing"])

const { t } = useI18n()
const MOVE_MS = 16
const PADDING = 16
/** A picture this much smaller than the screen is not worth the loss. */
const NEARLY = 0.9
const MAC = /Mac|iPhone|iPad/.test(navigator.platform || "")

const roomEl = ref(null)
const imgEl = ref(null)
const belowEl = ref(null)
const room = ref([0, 0])
const keyboard = useSoftKeyboard()
const typing = ref(false)
watch([typing, keyboard.isOpen], ([now, open]) => emit("typing", now && open))
/** The size it is drawn in: all of the screen within the room, never larger than it is. */
const drawn = computed(() => {
  const [width, height] = props.size
  const share = room.value[0] ? Math.min(1, room.value[0] / width, room.value[1] / height) : 1
  return [Math.max(1, Math.round(width * share)), Math.max(1, Math.round(height * share))]
})
/** The height that is left of the room, and where on the picture was pressed last, from its top. */
const left = ref(0)
const pressedAt = ref(0)
/** How far the picture is moved up to show that place. */
const lifted = computed(() => {
  const over = keyboard.isOpen.value ? drawn.value[1] - left.value : 0
  return over > 0 ? Math.round(Math.min(over, Math.max(0, pressedAt.value * drawn.value[1] - left.value / 2))) : 0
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
  const width = Math.max(0, el.clientWidth - PADDING)
  left.value = Math.max(0, el.clientHeight - PADDING - (belowEl.value?.offsetHeight || 0))
  if (!keyboard.isOpen.value || room.value[0] !== width) room.value = [width, left.value]
}

onMounted(() => {
  measure()
  sizes = new ResizeObserver(measure)
  sizes.observe(roomEl.value)
  // what stands under the picture comes and goes
  watch(belowEl, (el) => el && sizes.observe(el), { immediate: true, flush: "post" })
  watch(props.live.picture, draw, { immediate: true, flush: "sync" })
  watch(
    [drawn, () => props.size, pageZoom],
    ([[width], , zoom]) => {
      const share = (width * zoom * (window.devicePixelRatio || 1)) / props.size[0]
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

const at = (event) => pointAt(event, imgEl.value.getBoundingClientRect(), props.size)
const finger = fingerInput({ send, at, share: () => imgEl.value.getBoundingClientRect().width / props.size[0], touched: () => props.touched })
const byFinger = (event) => event.pointerType === "touch"

function flush() {
  clearTimeout(timer)
  timer = 0
  if (waiting && props.usable) emit("step", waiting)
  waiting = null
}

/** Moves go out as often as a picture can follow, everything else at once and after them. */
function send(step) {
  if (step.do === "move") {
    waiting = step
    timer ||= setTimeout(flush, MOVE_MS)
    return
  }
  flush()
  if (props.usable) emit("step", step)
}

function move(event) {
  if (byFinger(event)) return finger.move(event)
  if (!props.usable || !(pressed || props.held || document.activeElement === keysEl.value)) return
  send({ do: "move", ...at(event) })
}

function down(event) {
  if (!props.usable) return
  event.preventDefault()
  holdPointer(event)
  if (byFinger(event)) return finger.down(event)
  // Not for a finger: it would open the keyboard at every tap.
  focus()
  waiting = null
  pressed = true
  send({ do: "down", ...at(event), button: buttonOf(event) })
}

function up(event) {
  if (byFinger(event)) {
    const place = at(event).y / props.size[1]
    if (finger.up(event)) pressedAt.value = place
    return
  }
  if (!pressed) return
  pressed = false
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
const { told, onFrameKey } = useTakesKeys({ area: roomEl, frame: imgEl, take: focus })

onBeforeUnmount(() => {
  clearTimeout(timer)
  finger.stop()
  emit("typing", false)
  sizes?.disconnect()
})
defineExpose({ focus })
</script>
