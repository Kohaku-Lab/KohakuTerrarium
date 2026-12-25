<template><PlaceText :model-value="typed ?? modelValue" :before="before" :readonly="readonly" :label="label" :placeholder="placeholder" @update:model-value="typed = $event" @leave="leave" /></template>

<script setup>
import { onBeforeUnmount, ref } from "vue"

import PlaceText from "@/features/studio/design/text/PlaceText.vue"

/** A text in a file: it is written once the user leaves it, and stays typed when that fails. */
const props = defineProps({
  modelValue: { type: String, default: "" },
  before: { type: String, default: null },
  label: { type: String, required: true },
  placeholder: { type: String, default: "" },
  readonly: { type: Boolean, default: false },
  /** Writes the text; whether that worked. */
  write: { type: Function, required: true },
})

const typed = ref(null)

async function leave() {
  const text = typed.value
  if (text === null) return
  const same = text.trim() === props.modelValue.trim()
  if ((same || (await props.write(text.trim()))) && typed.value === text) typed.value = null
}
onBeforeUnmount(leave)
</script>
