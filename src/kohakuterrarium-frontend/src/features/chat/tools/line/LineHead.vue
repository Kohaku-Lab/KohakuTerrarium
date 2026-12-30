<template>
  <div class="kt-tap relative flex items-center gap-2 kt-text-caption px-3 py-1 min-h-8 [@media(pointer:coarse)]:min-h-11 cursor-pointer select-none min-w-0" :class="kind === 'subagent' ? 'bg-taaffeite/8 dark:bg-taaffeite/12' : 'bg-sapphire/8 dark:bg-sapphire/12'" @click="$emit('press')">
    <RowButton :aria-expanded="expanded" :aria-label="heard" data-testid="tool-toggle" />
    <slot />
    <span v-if="opens" class="i-carbon-chevron-down text-warm-400 transition-transform kt-text-micro shrink-0" :class="{ 'rotate-180': expanded }" />
  </div>
</template>

<script setup>
import RowButton from "@/design/RowButton.vue"

/** The closed line of a call or of a run of calls, which opens on a press; `heard` is what a screen reader says of it. */
defineProps({
  kind: { type: String, default: "tool" },
  expanded: { type: Boolean, default: false },
  opens: { type: Boolean, default: true },
  heard: { type: String, required: true },
})
defineEmits(["press"])
</script>
