<template>
  <button type="button" class="kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 py-2 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800 disabled:opacity-60" :aria-current="current || undefined">
    <span class="flex-1 min-w-0">
      <span class="block break-words text-[15.5px] leading-[21px]" :class="current ? 'font-semibold text-iolite dark:text-iolite-light' : 'text-warm-800 dark:text-warm-100'">{{ name }}</span>
      <span v-if="detail" class="block truncate text-[12.5px] leading-[18px] text-warm-600 dark:text-warm-400">{{ detail }}</span>
    </span>
    <span v-if="busy" class="i-carbon-circle-dash animate-spin text-aquamarine shrink-0" />
    <span v-else-if="current" class="i-carbon-checkmark text-lg text-iolite dark:text-iolite-light shrink-0" />
  </button>
</template>

<script setup>
/** One model to tap: its name, a line about it, a check on the one in use. */
defineProps({
  name: { type: String, required: true },
  detail: { type: String, default: "" },
  current: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
})
</script>
