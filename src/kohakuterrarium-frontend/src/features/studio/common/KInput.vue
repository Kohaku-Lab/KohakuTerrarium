<template>
  <input :value="modelValue" :type="type" :placeholder="placeholder" :disabled="disabled" :class="['kt-v2-edge w-full px-2.5 py-1.5 rounded-lg kt-text-body bg-[var(--v2-card)]', 'border', 'text-warm-800 dark:text-warm-200 placeholder:text-warm-500', 'focus:outline-none focus:border-iolite', 'transition-colors', disabled && 'opacity-60 cursor-not-allowed']" @input="$emit('update:modelValue', $event.target.value)" />
</template>

<script setup>
defineProps({
  modelValue: { type: [String, Number], default: "" },
  type: { type: String, default: "text" },
  placeholder: { type: String, default: "" },
  disabled: { type: Boolean, default: false },
})

defineEmits(["update:modelValue"])
</script>
