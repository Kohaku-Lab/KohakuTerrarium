<template>
  <h2 class="m-0 min-h-11 flex items-center gap-2 pl-4 pr-2 pt-1.5 text-xs font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400">
    {{ title }}<span v-if="count != null" class="font-mono font-normal tracking-normal text-warm-500">{{ count }}</span>
    <slot />
  </h2>
</template>

<script setup>
/** The heading of one group of rows: its name, how many, and a link in the slot. */
defineProps({ title: { type: String, required: true }, count: { type: Number, default: null } })
</script>
