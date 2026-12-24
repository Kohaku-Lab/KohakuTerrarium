<template>
  <button v-if="progress.running && !progress.open" type="button" class="flex flex-col justify-center gap-1 px-3 py-1.5 text-left hover:bg-iolite/10" data-test="update-line" @click="progress.open = true">
    <span class="w-full flex items-center gap-1.5 kt-text-body text-warm-700 dark:text-warm-200"
      ><span class="i-carbon-upgrade shrink-0 text-iolite dark:text-iolite-light" aria-hidden="true" /><span class="min-w-0 truncate">{{ t("software.progress.line", { percent: progress.percent }) }}</span></span
    >
    <span class="w-full h-0.5 rounded-full bg-iolite/20" aria-hidden="true"><span class="block h-full rounded-full bg-iolite-mark transition-[width]" :style="{ width: `${progress.percent}%` }" /></span>
  </button>
</template>

<script setup>
import { useUpdateProgressStore } from "@/features/shell/update/store/updateProgress"
import { useI18n } from "@/platform/i18n/i18n"

/** An update that runs in the background, on one line; a click opens its window. */
const progress = useUpdateProgressStore()
const { t } = useI18n()
</script>
