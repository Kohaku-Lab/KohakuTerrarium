<template>
  <button type="button" class="min-h-8 max-md:min-h-11 min-w-28 max-w-full px-2.5 flex items-center gap-2 rounded-lg border border-solid border-warm-300 dark:border-warm-700 bg-transparent kt-text-body text-warm-800 dark:text-warm-100 hover:bg-warm-200/40 dark:hover:bg-warm-800" :aria-label="heardAs" aria-haspopup="dialog" :aria-expanded="open" data-test="picker-pill" @click="$emit('open')">
    <span class="flex-1 min-w-0 truncate text-left">{{ label }}</span>
    <span class="i-carbon-chevron-down shrink-0 text-warm-500" aria-hidden="true" />
  </button>
</template>

<script setup>
/** What a setting has now; a press opens what there is to choose from. */
defineProps({
  open: { type: Boolean, default: false },
  label: { type: String, required: true },
  heardAs: { type: String, required: true },
})
defineEmits(["open"])
</script>
