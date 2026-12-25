<template>
  <div v-if="said" class="flex items-start gap-1.5 kt-text-caption text-warm-600 dark:text-warm-300" role="status" data-test="search-reading">
    <span class="shrink-0 mt-0.5" :class="reading === null && meaning === null ? 'i-carbon-information text-warm-400' : 'i-carbon-circle-dash animate-spin text-amber'" />
    <span class="whitespace-pre-line">{{ said }}</span>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { saidOfService } from "@/features/chat/message/refused/refusedTool.js"
import { useI18n } from "@/platform/i18n/i18n"

/** Says how much of a long session a search has seen so far, in percent, and that it goes by words only. */
const props = defineProps({
  reading: { type: Number, default: null },
  meaning: { type: Number, default: null },
  /** Why the search went by words only. */
  wordsOnly: { type: String, default: "" },
  found: { type: Boolean, default: false },
})

const { t } = useI18n()

const said = computed(() => {
  if (props.reading !== null)
    return t(props.found ? "sessionViewer.find.readingFound" : "sessionViewer.find.readingNone", {
      percent: props.reading,
    })
  if (props.meaning !== null) return t("sessionViewer.find.readingMeaning", { percent: props.meaning })
  if (!props.wordsOnly) return ""
  return `${t("sessionViewer.find.wordsOnly")}\n${saidOfService(t, props.wordsOnly) || props.wordsOnly}`
})
</script>
