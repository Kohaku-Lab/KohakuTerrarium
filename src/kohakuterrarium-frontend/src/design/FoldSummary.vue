<template>
  <summary class="kt-tap-around w-fit max-w-full flex items-center gap-1 list-none cursor-pointer select-none text-warm-500 hover:text-warm-700 dark:hover:text-warm-200">
    <span class="fold-mark i-carbon-chevron-right shrink-0 -ml-1 transition-transform" aria-hidden="true" />
    <span class="min-w-0"><slot /></span>
  </summary>
</template>

<script setup>
/** The line of a `<details>`: the chevron before its words turns down when it is open. */
</script>

<style scoped>
summary::-webkit-details-marker {
  display: none;
}
details[open] > summary > .fold-mark {
  transform: rotate(90deg);
}
</style>
