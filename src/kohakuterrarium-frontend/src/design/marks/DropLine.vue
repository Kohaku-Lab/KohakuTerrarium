<template>
  <span v-if="side" class="pointer-events-none absolute inset-x-0 z-10 h-[2px] bg-iolite-mark" :class="side === 'before' ? '-top-px' : '-bottom-px'" :data-side="side" data-test="drop-line" aria-hidden="true" />
</template>

<script setup>
/** Where a dragged row will stand: `side`, "before" or "after", of the row around it; "" for not here. */
defineProps({ side: { type: String, default: "" } })
</script>
