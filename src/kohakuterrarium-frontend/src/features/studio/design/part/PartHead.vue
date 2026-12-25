<template>
  <header>
    <span :class="icon" class="st-mute shrink-0" aria-hidden="true" />
    <h3 class="kt-text-emphasis font-semibold">{{ title }}</h3>
    <slot />
  </header>
</template>

<script setup>
/** The line above a section; the slot stands at its end. */
defineProps({
  icon: { type: String, required: true },
  title: { type: String, required: true },
})
</script>
