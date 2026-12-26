<template>
  <DialogFrame class="!z-[3000]" @close="$emit('answer', null)">
    <form class="flex-1 min-w-0 p-5 flex flex-col gap-4" data-test="plain-question" @submit.prevent="$emit('answer', { value })">
      <h2 class="m-0 kt-text-title font-semibold text-warm-800 dark:text-warm-100 break-words">{{ title }}</h2>
      <label class="flex flex-col gap-2 kt-text-body text-warm-700 dark:text-warm-200 whitespace-pre-line break-words">{{ message }}<input v-if="field" ref="first" v-model="value" class="input-field" type="text" /></label>
      <div class="mt-auto flex justify-end gap-2">
        <button type="button" class="btn-secondary" @click="$emit('answer', null)">{{ options.cancelButtonText }}</button>
        <button :ref="field ? undefined : 'first'" type="submit" class="btn-primary">{{ options.confirmButtonText }}</button>
      </div>
    </form>
  </DialogFrame>
</template>

<script setup>
import { onMounted, ref } from "vue"

import DialogFrame from "@/design/DialogFrame.vue"

/** A question with what the start of the page has, for when Element Plus's box cannot load; `answer` is null when the user wants none of it. */
const props = defineProps({
  message: { type: String, required: true },
  title: { type: String, required: true },
  options: { type: Object, required: true },
  /** Whether it asks for a line of text. */
  field: Boolean,
})
defineEmits(["answer"])

const value = ref(props.options.inputValue || "")
const first = ref(null)
onMounted(() => first.value?.focus())
</script>
