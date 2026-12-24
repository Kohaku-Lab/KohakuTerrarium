<template>
  <span class="room-face relative shrink-0 rounded-full flex items-center justify-center font-semibold uppercase bg-warm-200 dark:bg-warm-700 text-warm-700 dark:text-warm-200" aria-hidden="true">
    {{ Array.from(name)[0] || "" }}
    <span v-if="state" class="room-face__mark absolute flex items-center justify-center rounded-full"><CreatureMark :state="state" class="kt-text-micro" /></span>
  </span>
</template>

<script setup>
import CreatureMark from "@/design/CreatureMark.vue"

/** The round first letter of a creature, with what it does now when `state` is given. */
defineProps({ name: { type: String, default: "" }, state: { type: String, default: "" } })
</script>

<style scoped>
.room-face {
  width: 1.75rem;
  height: 1.75rem;
  font-size: var(--kt-fs-caption);
}
.room-face__mark {
  right: -2px;
  bottom: -2px;
  width: 12px;
  height: 12px;
  background: var(--room-under, var(--v2-panel));
}
/* The turning ring as a full line, which is seen at this size. */
.room-face__mark :deep(.animate-spin) {
  width: 9px;
  height: 9px;
  mask: none;
  background: none;
  border: 2px solid currentColor;
  border-right-color: transparent;
  border-radius: 50%;
}
</style>
