<template>
  <div class="kt-old-lines shrink-0 border-b kt-v2-line" role="status" data-test="old-lines">
    <div class="flex items-center gap-2 pl-3 pr-1.5 min-h-8 kt-text-caption">
      <span class="i-carbon-time shrink-0" aria-hidden="true" />
      <span class="flex-1 min-w-0 py-1.5">{{ t("reference.changed") }}</span>
      <button type="button" class="kt-old-lines__close shrink-0" :title="t('common.close')" :aria-label="t('common.close')" data-test="old-lines-close" @click="$emit('close')"><span class="i-carbon-close" /></button>
    </div>
    <pre class="kt-old-lines__text">{{ text }}</pre>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** What stood in lines the user asked about, over a file that no longer has them. */
defineProps({ text: { type: String, required: true } })
defineEmits(["close"])

const { t } = useI18n()
</script>

<style scoped>
.kt-old-lines {
  background: var(--kg-wash-amber);
  color: var(--kg-ink-amber);
}
.kt-old-lines__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  height: 1.75rem;
  border-radius: 0.25rem;
}
.kt-old-lines__text {
  max-height: 9rem;
  margin: 0;
  padding: 0 0.75rem 0.5rem 2.125rem;
  overflow: auto;
  color: var(--kg-text);
  background: none;
  font-family: var(--font-mono, ui-monospace, "Cascadia Mono", Consolas, monospace);
  font-size: var(--kt-fs-code);
  line-height: 1.25rem;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
@media (pointer: coarse) {
  .kt-old-lines__close {
    width: 2.75rem;
    height: 2.75rem;
  }
}
</style>
