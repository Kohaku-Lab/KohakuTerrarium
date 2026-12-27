<template>
  <svg viewBox="0 0 16 16" class="-rotate-90 shrink-0" :class="TONE[fill.tone]" :width="size" :height="size" aria-hidden="true">
    <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-opacity="0.3" stroke-width="3" />
    <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="3" :stroke-dasharray="`${(fill.pct / 100) * CIRC} ${CIRC}`" />
  </svg>
</template>

<script setup>
/** How full the context is, as a ring: `fill` has `pct` and `tone`. */
defineProps({ fill: { type: Object, required: true }, size: { type: Number, default: 14 } })

const CIRC = 2 * Math.PI * 6
const TONE = { ok: "text-warm-500 dark:text-warm-400", warn: "text-amber", bad: "text-coral" }
</script>
