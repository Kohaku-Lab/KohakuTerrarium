<template>
  <div ref="row" class="flex gap-2 py-1.5 overflow-x-auto scrollbar-none" role="group" :aria-label="label || undefined" @wheel="wheelAlong">
    <button v-for="option in options" :key="option.id" type="button" class="kt-choice max-w-[62vw]" :class="option.dim ? 'opacity-60' : ''" :aria-pressed="option.id === modelValue" :disabled="disabled" :data-test="testId ? `${testId}-${option.name || option.id || 'all'}` : undefined" @click="$emit('update:modelValue', option.id)">
      <span v-if="option.icon" :class="option.icon" class="shrink-0" /><span class="truncate">{{ option.label }}</span
      ><span v-if="option.count != null" class="kt-text-caption opacity-80">{{ option.count }}</span>
    </button>
    <slot />
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useChosenInView } from "@/design/choice/useChosenInView"
import { wheelAlong } from "@/design/dom/wheelAlong"

/**
 * One of a list of any length as low buttons in a line that scrolls sideways:
 * `{ id, label, icon, count, dim }`, `name` being its part of the test id.
 * A few fixed kinds are `Segments`.
 */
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
