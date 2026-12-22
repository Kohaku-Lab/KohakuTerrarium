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

import { useI18n } from "@/utils/i18n"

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
  background: #fbf0d9;
  color: #7a5200;
  font-size: 0.8125rem;
  white-space: nowrap;
}
html.dark .pearl-notice {
  background: #3a2e17;
  color: #f0c878;
}
.pearl-notice-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pearl-notice-icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 2rem;
  height: 2rem;
  border-radius: 0.5rem;
  font-size: 1rem;
}
.pearl-notice-icon:hover,
.pearl-notice-icon-on {
  background: rgba(150, 105, 10, 0.18);
}
.pearl-notice-go {
  flex: none;
  height: 2rem;
  margin-left: 0.375rem;
  padding: 0 0.75rem;
  border-radius: 0.5rem;
  background: #7a5200;
  color: #fff;
}
html.dark .pearl-notice-go {
  background: #f0c878;
  color: #2c2210;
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
