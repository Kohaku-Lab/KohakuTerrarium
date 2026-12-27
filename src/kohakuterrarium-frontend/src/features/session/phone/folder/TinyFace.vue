<template>
  <span class="kt-tiny-face" :data-state="state">
    <LookFace :id="look" :size="15"
      ><span class="kt-tiny-face__letter bg-warm-300 dark:bg-warm-600 text-warm-800 dark:text-warm-100">{{ letter }}</span></LookFace
    >
    <span v-if="state === 'away'" class="kt-tiny-face__away kt-v2-canvas"><span class="i-carbon-cloud-offline text-warm-600 dark:text-warm-300" /></span>
    <span v-else-if="unread" class="kt-tiny-face__news bg-amber" />
  </span>
</template>

<script setup>
import { computed } from "vue"

import LookFace from "@/features/looks/figure/LookFace.vue"

/** A creature in the closed folder: its face, or the first letter of its name; round it how it stands. */
const props = defineProps({
  name: { type: String, required: true },
  look: { type: String, default: "" },
  state: { type: String, default: "idle" },
  unread: { type: Boolean, default: false },
})
const letter = computed(() => Array.from(props.name)[0]?.toUpperCase() || "")
</script>

<style scoped>
.kt-tiny-face {
  position: relative;
  display: inline-flex;
  border-radius: 50%;
}
.kt-tiny-face[data-state="waiting"] {
  --round: var(--kt-color-amber, #d4920a);
  box-shadow:
    0 0 0 1px var(--v2-card),
    0 0 0 2.5px var(--round);
}
.kt-tiny-face[data-state="processing"] {
  --round: var(--kg-ink-aquamarine);
  box-shadow:
    0 0 0 1px var(--v2-card),
    0 0 0 2.5px var(--round);
}
.kt-tiny-face[data-state="away"] :deep(.look-face),
.kt-tiny-face[data-state="away"] .kt-tiny-face__letter {
  opacity: 0.5;
}
.kt-tiny-face__letter {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  font-size: var(--kt-fs-micro);
  font-weight: 600;
  line-height: 1;
}
.kt-tiny-face__away,
.kt-tiny-face__news {
  position: absolute;
  border-radius: 50%;
}
.kt-tiny-face__away {
  right: -4px;
  bottom: -4px;
  display: flex;
  width: 11px;
  height: 11px;
}
.kt-tiny-face__away > span {
  width: 11px;
  height: 11px;
}
.kt-tiny-face__news {
  top: -1px;
  right: -1px;
  width: 5px;
  height: 5px;
}
</style>
