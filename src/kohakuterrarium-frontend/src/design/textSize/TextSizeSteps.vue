<template>
  <div class="inline-flex flex-wrap items-center gap-0.5 text-warm-600 dark:text-warm-300" role="group" :aria-label="name" :data-test="`text-size-steps-${place}`">
    <button type="button" class="kt-text-step" :disabled="!canResize(place, -1)" :title="t('textSize.smaller')" :aria-label="t('textSize.smaller')" data-test="text-size-smaller" @click="resizeText(place, -1)"><span class="i-carbon-subtract" /></button>
    <output class="w-10 text-center font-mono kt-text-caption" data-test="text-size-now">{{ Math.round(textSize(place) * 100) }}%</output>
    <button type="button" class="kt-text-step" :disabled="!canResize(place, 1)" :title="t('textSize.larger')" :aria-label="t('textSize.larger')" data-test="text-size-larger" @click="resizeText(place, 1)"><span class="i-carbon-add" /></button>
    <button type="button" class="kt-text-step" :disabled="isUsualSize(place)" :title="t('textSize.usual')" :aria-label="t('textSize.usual')" data-test="text-size-usual" @click="resetTextSize(place)"><span class="i-carbon-reset" /></button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"
import { canResize, isUsualSize, resetTextSize, resizeText, textSize } from "@/platform/textSize/sizes"

/** The text size of one place: smaller, how large it is, larger, and back to the usual. */
const props = defineProps({ place: { type: String, required: true } })

const { t } = useI18n()
const name = computed(() => t(`textSize.place.${props.place}`))
</script>

<style scoped>
.kt-text-step {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  height: 1.75rem;
  border-radius: 0.375rem;
}
.kt-text-step:hover:enabled {
  background: rgb(120 110 98 / 0.14);
}
.kt-text-step:disabled {
  opacity: 0.35;
  cursor: default;
}
@media (pointer: coarse) {
  .kt-text-step {
    width: 2.75rem;
    height: 2.75rem;
  }
}
</style>
