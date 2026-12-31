<template>
  <button type="button" class="kt-voice-button" :class="{ 'is-on': voice.busy.value }" :title="title" :aria-label="title" :aria-pressed="voice.busy.value" :disabled="disabled || voice.state.value === 'writing'" data-test="voice-button" @mousedown.prevent @pointerdown="press" @pointerup="release" @pointercancel="release" @click="click" @contextmenu="touch && $event.preventDefault()"><span :class="voice.busy.value ? 'i-carbon-stop-filled' : 'i-carbon-microphone'" /></button>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted } from "vue"

import { displayAccelerator } from "@/platform/desktop/accelerator"
import { isSpeakKey, speakKey } from "@/features/voice/hearing/speakKey"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Starts and ends speaking into a message box: a press each, or one that is held. The same
 * with the keys of `speakKey()` while `takesKeys()`; Esc throws the recording away.
 */
const props = defineProps({
  voice: { type: Object, required: true }, // of `useVoiceInput`
  disabled: { type: Boolean, default: false },
  takesKeys: { type: Function, default: () => true },
})

/** A press longer than this was held: letting go ends the recording. It counts from when the
 * user pressed and let go, as a busy page hears of both later. */
const HOLD_MS = 450
const { t } = useI18n()
const touch = typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches
const title = computed(() => t(props.voice.busy.value ? "voice.stop" : touch ? "voice.speakTouch" : "voice.speak", { keys: displayAccelerator(speakKey()) }))

let since = 0
let handled = false

function press(event) {
  if (event.button || props.voice.busy.value) return
  // The finger may leave the button while it is held.
  event.currentTarget.setPointerCapture?.(event.pointerId)
  since = event.timeStamp
  handled = true
  void props.voice.start()
}
function release(event) {
  if (since && event.timeStamp - since > HOLD_MS) void props.voice.stop()
  since = 0
}
/** A press begins with the pointer; what is left is the end of speaking, and the keyboard. */
function click() {
  if (!handled) void props.voice.toggle()
  handled = false
}

let keySince = 0
/** The key that is down, by its `code`. */
let held = ""
function onKeydown(event) {
  if (props.voice.busy.value && event.key === "Escape") {
    event.preventDefault()
    event.stopPropagation()
    return void props.voice.cancel()
  }
  // It goes on repeating, and would write, when Control and Shift are let go first.
  if (event.repeat && held === event.code) return event.preventDefault()
  if (!isSpeakKey(event) || props.disabled || !props.takesKeys()) return
  event.preventDefault()
  if (event.repeat) return
  held = event.code
  if (!props.voice.busy.value) keySince = event.timeStamp
  void props.voice.toggle()
}
function onKeyup(event) {
  if (event.code !== held) return
  held = ""
  if (keySince && event.timeStamp - keySince > HOLD_MS) void props.voice.stop()
  keySince = 0
}
onMounted(() => {
  window.addEventListener("keydown", onKeydown, true)
  window.addEventListener("keyup", onKeyup, true)
})
onBeforeUnmount(() => {
  window.removeEventListener("keydown", onKeydown, true)
  window.removeEventListener("keyup", onKeyup, true)
})
</script>

<style scoped>
.kt-voice-button.is-on {
  color: var(--kg-ink-coral);
}
</style>
