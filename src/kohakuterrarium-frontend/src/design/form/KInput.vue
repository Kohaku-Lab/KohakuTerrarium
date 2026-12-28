<template>
  <SecretInput v-if="secret" :model-value="String(modelValue ?? '')" :placeholder="placeholder" :disabled="disabled" :class="look" @update:model-value="$emit('update:modelValue', $event)" />
  <input v-else :value="modelValue" :type="type" :step="type === 'number' ? 'any' : undefined" :placeholder="placeholder" :disabled="disabled" :class="look" @input="$emit('update:modelValue', $event.target.value)" />
</template>

<script setup>
import { computed } from "vue"

import SecretInput from "@/design/settings/SecretInput.vue"

const props = defineProps({
  modelValue: { type: [String, Number], default: "" },
  type: { type: String, default: "text" },
  /** For a key or a login: shown as dots. */
  secret: { type: Boolean, default: false },
  placeholder: { type: String, default: "" },
  disabled: { type: Boolean, default: false },
})

defineEmits(["update:modelValue"])

const look = computed(() => ["kt-v2-edge w-full px-2.5 py-1.5 rounded-lg kt-text-body bg-[var(--v2-card)]", "border", "text-warm-800 dark:text-warm-200 placeholder:text-warm-500", "focus:outline-none focus:border-iolite", "transition-colors", props.disabled && "opacity-60 cursor-not-allowed"])
</script>
