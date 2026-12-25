<template>
  <div ref="row" class="flex items-center gap-0.5 w-fit max-w-full min-w-0 rounded-lg bg-warm-100 dark:bg-warm-800 p-0.5 overflow-x-auto scrollbar-none" role="group" :aria-label="label || undefined" @wheel="wheelAlong">
    <button v-for="option in options" :key="option.id" type="button" class="kt-segment shrink-0 px-2.5 max-sm:px-2 py-1 rounded-md kt-text-body font-medium whitespace-nowrap transition-colors" :class="option.id === modelValue ? 'bg-white dark:bg-warm-900 text-iolite dark:text-iolite-light shadow-sm' : 'text-warm-600 dark:text-warm-300 hover:text-warm-800 dark:hover:text-warm-200'" :aria-pressed="option.id === modelValue" :disabled="disabled" :data-option="option.id" :data-test="testId ? `${testId}-${option.id || 'all'}` : undefined" @click="$emit('update:modelValue', option.id)">
      {{ option.label }}
      <span v-if="option.count != null" class="ml-1 kt-text-caption text-warm-500 font-normal">({{ option.count }})</span>
      <slot name="after" :option="option" />
    </button>
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useChosenInView } from "@/design/choice/useChosenInView"
import { wheelAlong } from "@/design/dom/wheelAlong"

/** One of a few fixed kinds, `{ id, label, count }`, in one bar. An open list is a `ChoiceRow`. A press on the chosen one is told too. The slot `after` follows a label. */
const props = defineProps({
  options: { type: Array, required: true },
  modelValue: { type: String, default: "" },
  label: { type: String, default: "" },
  disabled: { type: Boolean, default: false },
  testId: { type: String, default: "" },
})
defineEmits(["update:modelValue"])

const row = ref(null)
useChosenInView(row, () => props.modelValue)
</script>
