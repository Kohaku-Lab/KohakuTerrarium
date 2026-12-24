<template>
  <button :type="type" :disabled="disabled" :class="[icon && !$slots.default ? '' : 'kt-action', 'inline-flex items-center justify-center gap-1.5 rounded-md font-medium whitespace-nowrap transition-colors select-none', sizeClasses, variantClasses, disabled && 'opacity-50 cursor-not-allowed', !disabled && 'cursor-pointer']" @click="$emit('click', $event)">
    <div v-if="icon" :class="[icon, 'shrink-0', iconSizeClass]" />
    <slot />
  </button>
</template>

<script setup>
import { computed } from "vue"

/** A v2 button: primary, secondary, ghost or danger, in a small or regular height, with an optional icon. */
const props = defineProps({
  variant: { type: String, default: "secondary" },
  size: { type: String, default: "md" },
  type: { type: String, default: "button" },
  disabled: { type: Boolean, default: false },
  icon: { type: String, default: "" },
})

defineEmits(["click"])

const sizeClasses = computed(() => (props.size === "sm" ? "px-2 py-1 kt-text-body h-7" : "px-3 py-1.5 kt-text-body h-8"))
const iconSizeClass = computed(() => (props.size === "sm" ? "kt-text-body" : "kt-text-emphasis"))

const variantClasses = computed(() => {
  switch (props.variant) {
    case "primary":
      return "rounded-lg bg-iolite text-white hover:bg-iolite-shadow"
    case "danger":
      return "rounded-lg bg-[var(--kg-solid-coral)] text-white hover:bg-coral-shadow"
    case "ghost":
      return "rounded-lg bg-transparent text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800/60"
    default:
      return "kt-v2-edge kt-v2-panel rounded-lg border text-warm-700 dark:text-warm-200 hover:border-iolite/50"
  }
})
</script>
