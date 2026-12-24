<template>
  <div class="pearl-notice" role="status" data-test="pearl-notice">
    <span class="pearl-notice-text">{{ t("pearl.viewing", { n: version.number }) }}</span>
    <button type="button" class="pearl-notice-icon" :class="{ 'pearl-notice-icon-on': comparing }" :title="compareLabel" :aria-label="compareLabel" :aria-pressed="comparing" data-test="pearl-compare" @click="$emit('compare')"><span class="i-carbon-compare" /></button>
    <button type="button" class="pearl-notice-icon" :title="t('pearl.toLatest')" :aria-label="t('pearl.toLatest')" data-test="pearl-latest" @click="$emit('latest')"><span class="i-carbon-skip-forward" /></button>
    <button v-if="restorable" type="button" class="pearl-notice-go" :disabled="busy" data-test="pearl-restore" @click="$emit('restore')">{{ t("pearl.restore") }}</button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** One line above an earlier version: which one it is, compare, back to the latest, and restore. */
const props = defineProps({
  version: { type: Object, required: true },
  comparing: { type: Boolean, default: false },
  restorable: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
})
defineEmits(["compare", "latest", "restore"])

const { t } = useI18n()
const compareLabel = computed(() => t(props.comparing ? "pearl.compareOff" : "pearl.compare"))
</script>

<style scoped>
.pearl-notice {
  display: flex;
  flex: none;
  align-items: center;
  gap: 0.125rem;
  height: 2.75rem;
  padding: 0 0.5rem 0 0.75rem;
  border-bottom: 1px solid var(--color-border, rgba(160, 160, 160, 0.25));
  background: var(--kg-wash-amber);
  color: var(--kg-ink-amber);
  font-size: var(--kt-fs-body);
  white-space: nowrap;
}
.pearl-notice-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
}
.pearl-notice-icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 2rem;
  height: 2rem;
  border-radius: 0.5rem;
  font-size: var(--kt-fs-emphasis);
}
.pearl-notice-icon:hover,
.pearl-notice-icon-on {
  background: var(--kg-wash-amber);
}
.pearl-notice-go {
  flex: none;
  height: 2rem;
  margin-left: 0.375rem;
  padding: 0 0.75rem;
  border-radius: 0.5rem;
  background: var(--kg-solid-amber);
  color: #fff;
}
.pearl-notice-go:disabled {
  opacity: 0.5;
}
@media (max-width: 767px) {
  .pearl-notice {
    height: 3rem;
  }
  .pearl-notice-icon {
    width: 2.5rem;
    height: 2.5rem;
  }
  .pearl-notice-go {
    height: 2.25rem;
  }
}
</style>
