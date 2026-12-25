<template>
  <div class="flex flex-col gap-2" :data-test="`raise-change-${id}`">
    <div class="flex items-center gap-1">
      <button type="button" class="h-8 -ml-2 px-2 rounded-lg kt-text-caption font-medium text-iolite dark:text-iolite-light hover:bg-iolite/10 flex items-center gap-1.5" :aria-expanded="open" :data-test="`raise-before-${id}`" @click="open = !open"><span :class="open ? 'i-carbon-chevron-down' : 'i-carbon-compare'" aria-hidden="true" />{{ t("raise.change.show") }}</button>
      <button type="button" class="h-8 px-2 rounded-lg kt-text-caption text-warm-600 dark:text-warm-300 hover:bg-iolite/10 disabled:opacity-50 flex items-center gap-1.5" :disabled="busy || disabled" :data-test="`raise-take-back-${id}`" @click="$emit('take-back')"><span :class="busy ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-undo'" aria-hidden="true" />{{ t("raise.change.back") }}</button>
    </div>
    <div v-if="open" class="flex flex-col gap-2" :data-test="`raise-compared-${id}`">
      <div v-if="rows.length" class="kt-v2-card rounded-lg overflow-hidden flex flex-col" :data-test="`raise-words-${id}`">
        <p v-for="(row, at) in rows" :key="at" class="px-3 py-1.5 flex gap-2 kt-text-body text-warm-800 dark:text-warm-100" :class="row.kind === 'added' ? 'bg-sage/15' : 'bg-coral/15'">
          <span class="shrink-0 w-3 text-center select-none" :aria-label="t(row.kind === 'added' ? 'raise.change.after' : 'raise.change.before')">{{ SIGNS[row.kind] }}</span>
          <span class="min-w-0 whitespace-pre-line [overflow-wrap:anywhere]">
            <span v-if="row.label" class="mr-1.5 font-medium">{{ row.label }}</span
            ><span class="opacity-70">{{ row.pieces[0] }}</span
            >{{ row.pieces[1] }}<span class="opacity-70">{{ row.pieces[2] }}</span>
          </span>
        </p>
      </div>
      <div v-for="text in shown" :key="text.name" class="kt-v2-card rounded-lg overflow-hidden">
        <p class="px-3 py-1.5 font-mono kt-text-caption text-warm-600 dark:text-warm-300 truncate" :title="text.name">{{ text.name }}</p>
        <UnifiedDiff :hunks="textHunks(lines(text.before), lines(text.now))" class="max-h-96 overflow-y-auto" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { SIGNS } from "@/design/diff/diffLines"
import UnifiedDiff from "@/design/diff/UnifiedDiff.vue"
import { textHunks } from "@/features/questions/shown/compare"
import { comparedWords } from "@/features/studio/raise/anatomy/compared"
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

const rows = computed(() => (props.before ? comparedWords(props.before, props.now) : []))
/** The settings themselves are shown only when the words do not tell the change. */
const shown = computed(() => props.texts.filter((one) => one.name !== "config.yaml" || !rows.value.length))
</script>
