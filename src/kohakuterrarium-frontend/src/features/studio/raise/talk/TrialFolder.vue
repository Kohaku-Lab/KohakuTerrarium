<template>
  <button type="button" class="h-7 px-2 min-w-0 tight:shrink-0 max-w-64 rounded-md kt-text-caption text-warm-600 dark:text-warm-300 hover:bg-iolite/10 flex items-center justify-center gap-1 disabled:opacity-40" :title="`${t('raise.talk.folderHint')}\n${folder}`" :aria-label="apart ? t('raise.talk.folderApart') : baseName(folder)" :disabled="disabled" data-test="raise-folder" @click="choosing = true">
    <span class="i-carbon-folder shrink-0" /><span class="truncate tight:hidden">{{ apart ? t("raise.talk.folderApart") : baseName(folder) }}</span>
  </button>
  <FolderChoice v-model="choosing" :initial="apart ? '' : folder" @pick="(path) => $emit('pick', path)" />
</template>

<script setup>
import { ref } from "vue"

import { baseName } from "@/state/sessions/saved/historyRows"
import FolderChoice from "@/features/files/choosing/FolderChoice.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The folder the trial works in, and the choice of another. */
defineProps({
  folder: { type: String, required: true },
  /** Whether Studio made it for the trial. */
  apart: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})
defineEmits(["pick"])

const { t } = useI18n()
const choosing = ref(false)
</script>
