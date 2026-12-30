<template>
  <div class="flex flex-wrap gap-1.5" role="group" :aria-label="label || null">
    <span v-if="!options.length" class="kt-text-caption text-warm-500 pt-1">{{ empty }}</span>
    <span v-for="o in options" :key="o" class="kt-choice !p-0 !gap-0">
      <button type="button" class="h-full px-2.5 flex items-center gap-1" :aria-pressed="modelValue.includes(o)" :data-test="`chip-${o}`" @click="$emit('update:modelValue', toggleIn(modelValue, o))">
        <span v-if="prefix" class="opacity-60">{{ prefix }}</span
        >{{ o }}
        <span v-if="marked.includes(o)" class="kt-text-micro px-1 rounded bg-aquamarine/20" :class="modelValue.includes(o) ? '' : 'text-aquamarine-shadow dark:text-aquamarine-light'">{{ markLabel }}</span>
      </button>
      <button v-if="marked.includes(o)" type="button" class="h-full pr-2 -ml-1 flex items-center justify-center opacity-70 hover:opacity-100" :title="removeLabel" :aria-label="`${removeLabel} ${o}`" @click="$emit('remove', o)"><span class="i-carbon-close kt-text-caption" /></button>
    </span>
  </div>
</template>

<script setup>
import { toggleIn } from "@/state/sessions/adding/addPlan"

/** Low toggle buttons over `options`; `modelValue` is the selected subset. `marked` ones get a `markLabel` tag and a remove button. */
defineProps({
  options: { type: Array, required: true },
  modelValue: { type: Array, required: true },
  label: { type: String, default: "" },
  prefix: { type: String, default: "" },
  marked: { type: Array, default: () => [] },
  markLabel: { type: String, default: "" },
  empty: { type: String, default: "" },
  removeLabel: { type: String, default: "" },
})
defineEmits(["update:modelValue", "remove"])
</script>
