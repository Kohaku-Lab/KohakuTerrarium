<template>
  <textarea v-if="writing" ref="box" v-model="text" :rows="rows" class="st-forwhat" :aria-label="label" data-keeps-escape :data-test="`${testId}-text`" @blur="done" @keydown="onKey" />
  <button v-else type="button" class="st-forwhat" :title="label" :data-test="testId" @click="begin">
    <span class="[overflow-wrap:anywhere]" :class="[clamp, value ? '' : 'st-mute']">{{ value || empty }}</span>
  </button>
</template>

<script setup>
import { nextTick, ref } from "vue"

/** One sentence that a click makes a field; Enter or leaving it says `change`, Escape leaves it as it was. */
const props = defineProps({
  value: { type: String, default: "" },
  /** What stands there while nothing is said. */
  empty: { type: String, required: true },
  label: { type: String, required: true },
  rows: { type: Number, default: 3 },
  clamp: { type: String, default: "line-clamp-3" },
  testId: { type: String, required: true },
})
const emit = defineEmits(["change"])

const box = ref(null)
const writing = ref(false)
const text = ref("")

async function begin() {
  text.value = props.value
  writing.value = true
  await nextTick()
  box.value.focus()
}
function done() {
  if (!writing.value) return
  writing.value = false
  const said = text.value.trim().replace(/\s*\n\s*/g, " ")
  if (said !== props.value) emit("change", said)
}
function onKey(event) {
  if (event.isComposing || event.keyCode === 229) return
  if (event.key === "Escape") writing.value = false
  else if (event.key === "Enter") done()
  else return
  event.preventDefault()
  event.stopPropagation()
}
</script>
