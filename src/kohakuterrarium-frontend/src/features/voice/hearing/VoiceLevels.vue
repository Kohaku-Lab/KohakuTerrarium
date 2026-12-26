<template>
  <span class="kt-voice-levels" aria-hidden="true"><i v-for="(level, i) in levels" :key="i" :style="{ height: `${15 + level * 85}%` }" /></span>
</template>

<script setup>
/** How loud the last moments were, a bar each. */
defineProps({
  levels: { type: Array, required: true }, // 0 to 1
})
</script>

<style scoped>
.kt-voice-levels {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  height: 1rem;
}
.kt-voice-levels i {
  width: 2px;
  border-radius: 1px;
  background: var(--kg-mark-iolite);
}
</style>
