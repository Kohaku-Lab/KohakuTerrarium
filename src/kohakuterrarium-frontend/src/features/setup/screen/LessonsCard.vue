<template>
  <button type="button" class="kt-v2-card w-full min-h-14 px-4 py-3 flex items-start gap-3 text-left enabled:hover:bg-warm-100 dark:enabled:hover:bg-warm-800/60" :disabled="!!busy" data-test="setup-demo" @click="$emit('begin')">
    <span :class="busy === 'tutorial' ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-education'" class="mt-0.5 shrink-0 text-lg text-iolite" aria-hidden="true" />
    <span class="flex-1 min-w-0"
      ><span class="block text-sm font-medium text-warm-800 dark:text-warm-100">{{ view.texts[view.connected ? "tutorial_title" : "demo_title"].text }}</span
      ><span class="block text-[13px] leading-5 text-warm-500 dark:text-warm-400">{{ view.texts[view.connected ? "tutorial" : "demo"].text }}</span></span
    >
  </button>
</template>

<script setup>
/** Begins the five lessons, as the demo while no model is connected. */
defineProps({ view: { type: Object, required: true }, busy: { type: String, default: "" } })
defineEmits(["begin"])
</script>
