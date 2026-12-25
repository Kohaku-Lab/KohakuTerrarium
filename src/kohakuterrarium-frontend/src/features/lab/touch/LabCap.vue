<template>
  <div class="min-h-11 flex items-center gap-2 pl-4 pr-2 pt-1.5 text-xs font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400">
    <h2 class="m-0 min-w-0 flex items-center gap-2 text-xs font-semibold tracking-[0.05em]">
      {{ title }}<span v-if="count != null" class="font-mono font-normal tracking-normal text-warm-500">{{ count }}</span>
    </h2>
    <slot />
  </div>
</template>

<script setup>
/** The heading of one group of rows: its name, how many, and a link in the slot. */
defineProps({ title: { type: String, required: true }, count: { type: Number, default: null } })
</script>
