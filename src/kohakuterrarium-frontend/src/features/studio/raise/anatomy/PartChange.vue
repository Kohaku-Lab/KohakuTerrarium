<template>
  <div class="flex flex-col gap-2" :data-test="`raise-change-${id}`">
    <div class="flex items-center gap-1">
      <button type="button" class="h-8 -ml-2 px-2 rounded-lg kt-text-caption font-medium text-iolite dark:text-iolite-light hover:bg-iolite/10 flex items-center gap-1.5" :aria-expanded="open" :data-test="`raise-before-${id}`" @click="open = !open"><span :class="open ? 'i-carbon-chevron-down' : 'i-carbon-compare'" aria-hidden="true" />{{ t("raise.change.show") }}</button>
      <button type="button" class="h-8 px-2 rounded-lg kt-text-caption text-warm-600 dark:text-warm-300 hover:bg-iolite/10 disabled:opacity-50 flex items-center gap-1.5" :disabled="busy || disabled" :data-test="`raise-take-back-${id}`" @click="$emit('take-back')"><span :class="busy ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-undo'" aria-hidden="true" />{{ t("raise.change.back") }}</button>
    </div>
    <div v-if="open" class="flex flex-col gap-2" :data-test="`raise-compared-${id}`">
      <template v-if="worded">
        <div v-for="one in sides" :key="one.id" class="kt-v2-card rounded-lg px-3 py-2 flex flex-col gap-1" :class="one.id === 'before' ? 'opacity-80' : ''">
          <span class="kt-text-micro uppercase tracking-wider text-warm-500">{{ t(`raise.change.${one.id}`) }}</span>
          <PartWords :part="one.part" />
        </div>
      </template>
      <div v-for="text in shown" :key="text.name" class="kt-v2-card rounded-lg overflow-hidden">
        <p class="px-3 py-1.5 font-mono kt-text-caption text-warm-600 dark:text-warm-300 truncate" :title="text.name">{{ text.name }}</p>
        <UnifiedDiff :hunks="textHunks(lines(text.before), lines(text.now))" class="max-h-96 overflow-y-auto" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import UnifiedDiff from "@/design/diff/UnifiedDiff.vue"
import { textHunks } from "@/features/questions/shown/compare"
import PartWords from "@/features/studio/raise/anatomy/PartWords.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** What an answer of the keeper changed in one part: before and after on one press, taken back on another. */
const props = defineProps({
  id: { type: String, required: true },
  /** The part in words, as it was and as it is. */
  before: { type: Object, default: null },
  now: { type: Object, required: true },
  /** The texts behind it, of `changedParts()`. */
  texts: { type: Array, default: () => [] },
  busy: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})
defineEmits(["take-back"])

const { t } = useI18n()
const open = ref(false)
/** The last line end begins no line of its own. */
const lines = (text) => text.replace(/\n$/, "")

const wordsOf = (part) => JSON.stringify([part?.lead, part?.lines?.map(({ label, text }) => [label, text]), part?.from])
const worded = computed(() => !!props.before && wordsOf(props.before) !== wordsOf(props.now))
const sides = computed(() => [
  { id: "before", part: props.before },
  { id: "after", part: props.now },
])
/** The settings themselves are shown only when the words do not tell the change. */
const shown = computed(() => props.texts.filter((one) => one.name !== "config.yaml" || !worded.value))
</script>
