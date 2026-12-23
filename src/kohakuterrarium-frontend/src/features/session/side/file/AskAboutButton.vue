<template>
  <button type="button" class="kt-ask-about" data-test="ask-about" @mousedown.prevent @click="$emit('ask')"><span class="i-carbon-chat" aria-hidden="true" />{{ t("reference.askThis") }}</button>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** The button beside marked lines; a press on it leaves the mark where it is. */
defineEmits(["ask"])

const { t } = useI18n()
</script>

<style scoped>
.kt-ask-about {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  height: 1.75rem;
  margin-block: 0.25rem;
  padding: 0 0.625rem;
  border: 1px solid var(--kg-edge-iolite);
  border-radius: 0.5rem;
  background: var(--kg-card);
  color: var(--kg-ink-iolite);
  font-family: var(--font-sans, system-ui, sans-serif);
  font-size: 0.75rem;
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  box-shadow: 0 2px 8px rgb(0 0 0 / 0.18);
}
.kt-ask-about:hover {
  background: linear-gradient(var(--kg-wash-iolite), var(--kg-wash-iolite)), var(--kg-card);
}
@media (pointer: coarse) {
  .kt-ask-about {
    height: 2.75rem;
    padding: 0 0.875rem;
  }
}
</style>
