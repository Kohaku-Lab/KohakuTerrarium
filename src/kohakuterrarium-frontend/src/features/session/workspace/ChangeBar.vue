<template>
  <div class="kt-change-bar kt-v2-line shrink-0 flex flex-wrap items-center gap-x-1.5 pl-3 pr-1.5 border-b kt-text-caption" data-test="change-bar">
    <template v-if="marks.length">
      <span class="kt-change-bar__edge" aria-hidden="true" />
      <span class="truncate" data-test="change-bar-count">{{ t("change.count", { name: names, n: marks.length }) }}</span>
      <button type="button" class="kt-change-bar__step" :title="t('change.previous')" :aria-label="t('change.previous')" data-test="change-previous" @click="step(-1)"><span class="i-carbon-chevron-up" /></button>
      <button type="button" class="kt-change-bar__step" :title="t('change.next')" :aria-label="t('change.next')" data-test="change-next" @click="step(1)"><span class="i-carbon-chevron-down" /></button>
      <span class="flex-1" />
      <UndoButton v-for="creature in creatures" :key="creature" :host="hosts[creature]" :items="itemsOf(creature)" :label="creatures.length > 1 ? `${t('change.undoFile')} (${creature})` : t('change.undoFile')" @problem="onProblem" />
    </template>
    <p v-if="problem" class="basis-full m-0 py-1.5 text-[color:var(--kg-ink-amber)]" role="status" data-test="change-bar-problem">{{ problem }}</p>
  </div>
</template>

<script setup>
import { computed } from "vue"

import UndoButton from "@/features/chat/tools/change/UndoButton.vue"
import { useUndoHosts } from "@/features/session/model/changes/provideChanges"
import { useI18n } from "@/platform/i18n/i18n"

/** Over an open file that creatures changed: how many places (`marks`), a way from one to the next, and undo for the file. `problem` says what was not taken back, also when no place is left. */
const props = defineProps({
  marks: { type: Array, required: true },
  current: { type: String, default: "" },
  problem: { type: String, default: "" },
  onProblem: { type: Function, required: true },
})
const emit = defineEmits(["pick"])

const { t } = useI18n()
const names = computed(() => [...new Set(props.marks.map(({ item }) => item.change.by || item.creature))].join(", "))
const creatures = computed(() => [...new Set(props.marks.map(({ item }) => item.creature))])

const hostOf = useUndoHosts()
const hosts = computed(() => Object.fromEntries(creatures.value.map((creature) => [creature, hostOf(() => creature)])))

/** The shown places of one creature, by change and oldest first. */
function itemsOf(creature) {
  const items = new Map()
  for (const { item, n } of props.marks) {
    if (item.creature !== creature) continue
    const kept = items.get(item.change.id) || { change: item.change, call: item.call, only: [] }
    kept.only.push(n)
    items.set(item.change.id, kept)
  }
  return [...items.values()]
}

function step(by) {
  const at = props.marks.findIndex((mark) => mark.id === props.current)
  const count = props.marks.length
  emit("pick", props.marks[at < 0 ? (by > 0 ? 0 : count - 1) : (at + by + count) % count].id)
}
</script>

<style scoped>
.kt-change-bar {
  min-height: 2rem;
  color: var(--kg-text);
}
.kt-change-bar__edge {
  width: 3px;
  height: 0.875rem;
  background: var(--kg-mark-sage);
}
.kt-change-bar__step {
  display: grid;
  place-items: center;
  width: 1.5rem;
  height: 1.5rem;
  padding: 0;
  border: 0;
  border-radius: 0.375rem;
  background: none;
  color: inherit;
  cursor: pointer;
}
.kt-change-bar__step:hover {
  background: var(--kg-wash-iolite);
}
@media (pointer: coarse) {
  .kt-change-bar__step {
    width: 2.75rem;
    height: 2.75rem;
  }
}
</style>
