<template>
  <span class="shrink-0 inline-flex items-center justify-center">
    <slot v-if="entry.gem" />
    <span v-else :class="entry.icon" />
  </span>
</template>

<script setup>
/** The picture before something that was found: its icon, or for a Gems the face in the slot. */
defineProps({ entry: { type: Object, required: true } })
</script>
