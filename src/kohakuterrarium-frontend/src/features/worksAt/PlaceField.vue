<template>
  <label class="flex flex-col gap-1">
    <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ label }}</span>
    <input :value="modelValue" class="kt-v2-edge kt-v2-panel h-9 [@media(pointer:coarse)]:h-11 px-3 rounded-lg border kt-text-body [@media(pointer:coarse)]:text-base text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite" :class="mono ? 'font-mono' : ''" :placeholder="placeholder" autocapitalize="off" autocomplete="off" autocorrect="off" spellcheck="false" :data-test="testId" @input="$emit('update:modelValue', $event.target.value)" />
    <span v-if="hint" class="kt-text-caption text-warm-500">{{ hint }}</span>
  </label>
</template>

<script setup>
/** A line to fill in for a place. */
defineProps({
  modelValue: { type: String, default: "" },
  label: { type: String, required: true },
  hint: { type: String, default: "" },
  placeholder: { type: String, default: "" },
  mono: { type: Boolean, default: false },
  testId: { type: String, default: "" },
})
defineEmits(["update:modelValue"])
</script>
