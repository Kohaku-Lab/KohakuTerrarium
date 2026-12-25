<template>
  <p class="m-0 mb-1 max-w-full self-start flex items-center gap-1.5 kt-text-caption font-medium text-warm-600 dark:text-warm-300" data-test="speaker">
    <LookFace :id="speaker.look" :size="20"><span :class="speaker.icon" class="shrink-0 kt-text-body text-iolite dark:text-iolite-light" aria-hidden="true" /></LookFace>
    <span class="min-w-0 truncate" :title="speaker.name">{{ speaker.name }}</span>
  </p>
</template>

<script setup>
import LookFace from "@/features/looks/figure/LookFace.vue"

/** Above an answer: the face and the name of who gives it (`speaker.js`). */
defineProps({ speaker: { type: Object, required: true } })
</script>
