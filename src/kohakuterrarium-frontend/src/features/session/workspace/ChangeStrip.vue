<template>
  <div class="kt-change-strip" data-test="change-strip">
    <div class="kt-change-strip__row">
      <span class="truncate">{{ t(mark.to < mark.from ? "change.gone" : "change.by", { name: who }) }}</span>
      <UndoButton :host="host" :items="[{ change: mark.item.change, call: mark.item.call, only: [mark.n] }]" @problem="onProblem" />
      <button v-if="mark.before" type="button" class="kt-change-strip__link" :aria-expanded="before" data-test="change-before" @click="before = !before">{{ t(before ? "change.beforeHide" : "change.before") }}</button>
      <span class="flex-1" />
      <button type="button" class="kt-change-strip__link" :title="t('common.close')" :aria-label="t('common.close')" data-test="change-strip-close" @click="$emit('close')"><span class="i-carbon-close" /></button>
    </div>
    <pre v-if="before" class="kt-change-strip__before" data-test="change-before-text">{{ mark.before.replace(/\n$/, "") }}</pre>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import UndoButton from "@/features/chat/tools/change/UndoButton.vue"
import { useUndoHosts } from "@/features/session/model/changes/provideChanges"
import { useI18n } from "@/platform/i18n/i18n"

/** Below lines a creature changed: who it was, undo of this place, and what stood there before. */
const props = defineProps({
  mark: { type: Object, required: true },
  onProblem: { type: Function, required: true },
})
defineEmits(["close"])

const { t } = useI18n()
const host = useUndoHosts()(() => props.mark.item.creature)
const before = ref(false)
const who = computed(() => props.mark.item.change.by || props.mark.item.creature)
</script>

<style scoped>
.kt-change-strip {
  border-block: 1px solid var(--kg-edge-sage);
  background: var(--kg-card);
  color: var(--kg-text);
  font-family: var(--font-sans, system-ui, sans-serif);
  font-size: var(--kt-fs-caption);
}
.kt-change-strip__row {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  min-height: 1.875rem;
  padding-inline: 0.625rem 0.375rem;
}
.kt-change-strip__link {
  display: inline-flex;
  align-items: center;
  min-height: 1.5rem;
  padding: 0 0.5rem;
  border: 0;
  border-radius: 0.375rem;
  background: none;
  color: var(--kg-text);
  font: inherit;
  white-space: nowrap;
  cursor: pointer;
}
.kt-change-strip__link:hover {
  background: var(--kg-wash-iolite);
}
.kt-change-strip__before {
  max-height: 12rem;
  margin: 0;
  padding: 0.125rem 0;
  overflow: auto;
  background: color-mix(in srgb, var(--kg-mark-coral) 14%, transparent);
  color: var(--kg-text);
  font-family: var(--font-mono, ui-monospace, "Cascadia Mono", Consolas, monospace);
  font-size: var(--kt-fs-body);
  line-height: 1.25rem;
  white-space: pre;
}
</style>
