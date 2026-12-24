<template>
  <span class="shrink-0 inline-flex items-center justify-center">
    <GemFace v-if="entry.gem" :look="entry.look" :state="entry.gem" :size="20" part="head" class="-mx-0.5" />
    <span v-else :class="entry.icon" />
  </span>
</template>

<script setup>
import GemFace from "@/features/gems/face/GemFace.vue"

/** The picture before something that was found: its icon, or the face of a Gem. */
defineProps({ entry: { type: Object, required: true } })
</script>
