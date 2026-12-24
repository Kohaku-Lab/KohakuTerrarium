<template>
  <button v-if="possible" type="button" class="kt-undo" :disabled="busy" :title="t(undone ? 'change.againHint' : 'change.undoHint')" data-test="undo" @click.stop="turn"><span :class="undone ? 'i-carbon-redo' : 'i-carbon-undo'" aria-hidden="true" />{{ label && !undone ? label : t(undone ? "change.again" : "change.undo") }}</button>
</template>

<script setup>
import { useUndoing } from "@/features/chat/tools/change/useUndoing"
import { useI18n } from "@/platform/i18n/i18n"

/** Takes `items` (`{change, call, only?}`) back, or makes them again; `problem` says what stayed and why. */
const props = defineProps({
  host: { type: Object, default: null },
  items: { type: Array, required: true },
  label: { type: String, default: "" },
  // A prop, since the button may be gone by the time the answer comes.
  onProblem: { type: Function, required: true },
})

const { t } = useI18n()
const { busy, possible, undone, turn } = useUndoing(
  props.host,
  () => props.items,
  (text) => props.onProblem(text),
)
</script>

<style scoped>
.kt-undo {
  display: inline-flex;
  align-items: center;
  gap: 0.3125rem;
  flex: none;
  min-height: 1.5rem;
  padding: 0 0.5rem;
  border: 0;
  border-radius: 0.375rem;
  background: none;
  color: var(--kg-ink-iolite);
  font-family: var(--font-sans, system-ui, sans-serif);
  font-size: var(--kt-fs-caption);
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
}
@media (hover: hover) {
  .kt-undo:hover {
    background: var(--kg-wash-iolite);
  }
}
.kt-undo:disabled {
  opacity: 0.5;
  cursor: default;
}
@media (pointer: coarse) {
  .kt-undo {
    min-height: 2.75rem;
    padding: 0 0.75rem;
    font-size: var(--kt-fs-body);
  }
}
</style>
