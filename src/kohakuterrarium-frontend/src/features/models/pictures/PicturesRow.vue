<template>
  <button type="button" class="w-full min-h-9 max-md:min-h-11 px-2 flex items-center gap-2 rounded-md text-left kt-text-caption text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" :aria-expanded="open" data-test="pictures-row" @click="$emit('toggle')">
    <span class="shrink-0" :class="open ? 'i-carbon-chevron-left' : 'i-carbon-image'" aria-hidden="true" />
    <span class="shrink-0 font-medium">{{ t("pictureModel.pictures") }}</span>
    <span class="flex-1 min-w-0 truncate" :title="told.model">{{ pictureWords(told, t) }}</span>
    <span v-if="!told.works" class="shrink-0 text-amber-shadow dark:text-amber-light">{{ t("pictureModel.needsKey") }}</span>
    <span v-if="!open" class="i-carbon-chevron-right shrink-0" aria-hidden="true" />
  </button>
</template>

<script setup>
import { pictureWords } from "@/features/models/pictures/usePictures"
import { useI18n } from "@/platform/i18n/i18n"

/** Which model draws, in one quiet line beside the models that talk. */
defineProps({
  told: { type: Object, required: true },
  open: { type: Boolean, default: false },
})
defineEmits(["toggle"])

const { t } = useI18n()
</script>
