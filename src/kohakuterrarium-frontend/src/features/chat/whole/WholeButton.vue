<template>
  <button type="button" class="whole-button kt-tap-around" aria-haspopup="dialog" data-test="whole-open" @click.stop="$emit('open')"><span class="i-carbon-maximize" aria-hidden="true" />{{ t("chat.whole.open") }}</button>
</template>

<script setup>
import { useSharedT } from "@/platform/i18n/sharedT"

/** Stands below something that is cut and opens all of it. */
defineEmits(["open"])
const t = useSharedT()
</script>

<style scoped>
.whole-button {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  min-height: 1.75rem;
  padding-block: 0;
  border: 0;
  background: none;
  color: var(--kg-ink-iolite);
  font: inherit;
  font-size: var(--kt-fs-caption);
  cursor: pointer;
}
.whole-button:hover {
  text-decoration: underline;
}
@media (pointer: coarse) {
  .whole-button {
    min-height: 2.75rem;
  }
}
</style>
