<template>
  <div class="flex items-start gap-1.5 text-[12px] text-warm-600 dark:text-warm-300" role="status" data-test="search-reading">
    <span class="i-carbon-circle-dash animate-spin shrink-0 mt-0.5 text-amber" />
    <span>{{ t(found ? "sessionViewer.find.readingFound" : "sessionViewer.find.readingNone", { percent }) }}</span>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** Says that a search has seen only a part of a long session so far. */
defineProps({
  percent: { type: Number, required: true },
  found: { type: Boolean, default: false },
})

const { t } = useI18n()
</script>
