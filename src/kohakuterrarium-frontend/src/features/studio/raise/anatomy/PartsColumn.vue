<template>
  <nav class="flex flex-col divide-y divide-[var(--v2-line)]" :aria-label="t('raise.parts')" data-test="raise-parts">
    <div v-for="part in parts" :key="part.id" class="group relative transition-colors hover:bg-iolite/5" :data-test="`raise-row-${part.id}`" :data-fresh="isMarked(part.id) || undefined">
      <span v-if="isMarked(part.id)" class="absolute left-0 inset-y-2 w-0.5 rounded-full bg-iolite-mark" aria-hidden="true" />
      <button type="button" class="w-full px-4 pt-3 text-left flex flex-col gap-1" :class="changes.has(part.id) ? 'pb-1' : 'pb-3'" :data-test="`raise-part-${part.id}`" @click="open(part.id)">
        <span class="flex items-center gap-2 kt-text-caption text-warm-500">
          <span :class="part.icon" class="shrink-0" aria-hidden="true" />
          <span class="flex-1 min-w-0">{{ part.title }}</span>
          <span v-if="unsaved.has(part.id)" class="w-1.5 h-1.5 rounded-full bg-iolite-mark" :title="t('studio.frame.unsaved')" :data-test="`raise-unsaved-${part.id}`" />
          <span v-else-if="isMarked(part.id)" class="text-iolite dark:text-iolite-light">{{ t("raise.changed") }}</span>
          <span class="i-carbon-chevron-right shrink-0 opacity-0 group-hover:opacity-100 group-focus-within:opacity-100" aria-hidden="true" />
        </span>
        <PartWords :part="part" />
      </button>
      <PartChange v-if="changes.has(part.id)" :id="part.id" class="px-4 pb-3" :before="before.find((one) => one.id === part.id)" :now="part" :texts="changes.get(part.id)" :busy="busy === part.id" @take-back="$emit('take-back', part.id)" />
    </div>
  </nav>
</template>

<script setup>
import { reactive, watch } from "vue"

import PartChange from "@/features/studio/raise/anatomy/PartChange.vue"
import PartWords from "@/features/studio/raise/anatomy/PartWords.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** Every part of the creature as a paragraph. A part whose words change while the page is open is marked until it is looked at. */
const props = defineProps({
  /** What `describe()` tells. */
  parts: { type: Array, default: () => [] },
  /** The ids of the parts with changes that are not saved. */
  unsaved: { type: Set, default: () => new Set() },
  /** What the last answer of the keeper changed, of `changedParts()`, and the parts as they were. */
  changes: { type: Map, default: () => new Map() },
  before: { type: Array, default: () => [] },
  /** The part that is being taken back. */
  busy: { type: String, default: "" },
  /** The creature they belong to: another one starts without marks. */
  creature: { type: String, default: "" },
})
const emit = defineEmits(["open", "take-back"])

const { t } = useI18n()
const fresh = reactive(new Set())

const isMarked = (id) => props.changes.has(id) || fresh.has(id)

const wordsOf = (parts) => new Map(parts.map((one) => [one.id, JSON.stringify([one.lead, one.lines, one.from])]))

watch(
  () => [props.creature, wordsOf(props.parts)],
  ([creature, words], [before, old]) => {
    if (creature !== before) return fresh.clear()
    for (const [id, said] of words) if (old.has(id) && old.get(id) !== said) fresh.add(id)
  },
)

function open(id) {
  fresh.delete(id)
  emit("open", id)
}
</script>
