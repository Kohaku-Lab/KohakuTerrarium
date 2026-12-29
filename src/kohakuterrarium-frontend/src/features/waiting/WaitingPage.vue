<template>
  <div class="kt-tap kt-v2 kt-v2-canvas h-full overflow-y-auto" data-test="waiting-page">
    <div class="max-w-3xl mx-auto px-0 sm:px-3 pb-8" :class="isCompact ? 'pt-1' : 'pt-5'">
      <h1 v-if="!isCompact" class="m-0 mb-2 px-4 kt-text-title font-semibold text-warm-800 dark:text-warm-100">{{ t("question.list") }}</h1>
      <WaitingAnswers v-if="waiting.all.value.length || waiting.unsent.value.length" />
      <p v-else class="m-0 px-4 py-10 text-center kt-text-body text-warm-500" data-test="waiting-empty">{{ t("question.listEmpty") }}</p>
    </div>
  </div>
</template>

<script setup>
import WaitingAnswers from "@/features/waiting/WaitingAnswers.vue"
import { useWaiting } from "@/features/waiting/useWaiting"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The page of everything that is open for the user in any session. */
const { t } = useI18n()
const { isCompact } = useDensity()
const waiting = useWaiting()
</script>
