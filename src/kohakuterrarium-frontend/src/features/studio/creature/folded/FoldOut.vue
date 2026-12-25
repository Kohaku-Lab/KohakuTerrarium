<template>
  <div class="kt-v2-card overflow-hidden">
    <button type="button" :aria-expanded="open" class="w-full px-4 py-3 flex items-center gap-2 text-left hover:bg-iolite/5 transition-colors" @click="open = !open">
      <div :class="[open ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right', 'kt-text-body text-warm-500 shrink-0']" />
      <div v-if="icon" :class="[icon, 'kt-text-body text-iolite dark:text-iolite-light shrink-0']" />
      <span class="flex-1 kt-text-body font-medium text-warm-800 dark:text-warm-200">
        {{ title }}
      </span>
      <span v-if="count" class="kt-text-caption text-warm-500 tabular-nums">{{ count }}</span>
    </button>
    <div v-if="open" class="px-4 pb-3 pt-1">
      <slot />
    </div>
  </div>
</template>

<script setup>
import { ref } from "vue"

defineProps({
  title: { type: String, required: true },
  icon: { type: String, default: "" },
  count: { type: Number, default: null },
})

const open = ref(false)
</script>
