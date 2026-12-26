<template>
  <div v-if="reading || readingProblem" class="kt-v2-b flex items-center gap-2 min-w-0 px-2.5 py-1.5 rounded-lg border kt-text-caption" :class="reading ? 'border-iolite/25 bg-iolite/5' : 'bg-amber/10 border-amber/30'" data-test="reading-line">
    <span class="shrink-0" :class="reading ? 'i-carbon-volume-up text-iolite dark:text-iolite-light' : 'i-carbon-volume-mute text-amber-shadow dark:text-amber-light'" aria-hidden="true" />
    <span class="flex-1 min-w-0 truncate text-warm-600 dark:text-warm-300">{{ said }}</span>
    <button type="button" class="shrink-0 min-h-6 [@media(pointer:coarse)]:min-h-11 px-1.5 [@media(pointer:coarse)]:px-3 border-0 bg-transparent rounded-md kt-text-caption font-medium text-iolite dark:text-iolite-light hover:bg-iolite/10" data-test="reading-stop" @mousedown.prevent @click="end">{{ t(reading ? "voice.stopReading" : "voice.close") }}</button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { reading, readingProblem, stopReading } from "@/features/voice/reading/reader"
import { useI18n } from "@/platform/i18n/i18n"

/** Over the message box while an answer is read aloud: whose it is, how many wait, and the end of it. */
const { t } = useI18n()
const said = computed(() => {
  if (!reading.value) return t("voice.readFailed", { error: readingProblem.value })
  const { who, waits } = reading.value
  return [who ? t("voice.readingWho", { who }) : t("voice.reading"), waits && t("voice.readWaits", { n: waits })].filter(Boolean).join(" · ")
})

function end() {
  stopReading()
  readingProblem.value = ""
}
</script>
