<template>
  <div>
    <div class="st-tile"><span :class="icon" aria-hidden="true" /></div>
    <h2 class="kt-text-title font-medium font-mono [overflow-wrap:anywhere]">{{ name }}</h2>
    <p class="st-mute kt-text-caption mt-1 [overflow-wrap:anywhere]">{{ about }}</p>
  </div>
</template>

<script setup>
/** A part of a creature in the middle of its stage. */
defineProps({
  icon: { type: String, required: true },
  name: { type: String, required: true },
  about: { type: String, default: "" },
})
</script>
