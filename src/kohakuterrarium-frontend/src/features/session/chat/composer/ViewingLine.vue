<template>
  <div v-if="file" class="flex items-center gap-1.5 min-w-0 pl-1 kt-text-caption text-warm-500" data-test="viewing">
    <span class="i-carbon-view shrink-0" aria-hidden="true" />
    <span class="min-w-0 truncate" :title="`${signsShown(file.path)}\n${t('reference.viewingHint')}`"
      >{{ t("reference.viewing") }} <span class="font-mono text-warm-700 dark:text-warm-300">{{ signsShown(name) }}</span></span
    >
    <button type="button" class="kt-viewing-off shrink-0 inline-flex items-center justify-center w-5 h-5 rounded hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('reference.leaveOut')" :aria-label="t('reference.leaveOut')" data-test="viewing-leave-out" @click="viewing.leaveOut()"><span class="i-carbon-close" /></button>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed } from "vue"

import { placeName } from "@/features/files/reference/fileReference"
import { baseName } from "@/features/files/languageOf"
import { useI18n } from "@/platform/i18n/i18n"

/** Over the message box: the open file and marked lines that the next message tells the creature of. */
const props = defineProps({
  // The session's `viewing` (`model/files/reference/viewing.js`).
  viewing: { type: Object, required: true },
})

const { t } = useI18n()
const file = computed(() => props.viewing.file.value)
const name = computed(() => placeName(baseName(file.value.path), file.value.lines))
</script>

<style scoped>
@media (pointer: coarse) {
  .kt-viewing-off {
    width: 2.25rem;
    height: 2.25rem;
  }
}
</style>
