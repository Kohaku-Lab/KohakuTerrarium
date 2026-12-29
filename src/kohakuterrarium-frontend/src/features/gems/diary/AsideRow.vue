<template>
  <button type="button" class="kt-tap-around max-w-full flex items-start gap-1.5 text-left kt-text-caption text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200" :aria-expanded="open" data-test="gem-aside" @click="$emit('toggle')">
    <time class="shrink-0 tabular-nums">{{ clockTime(at) }}</time
    ><span class="min-w-0 break-words">{{ t("gems.stream.aside", { n: count }) }}</span
    ><span :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" class="mt-[0.2em] shrink-0" />
  </button>
</template>

<script setup>
import { clockTime } from "@/platform/time/clockTime"
import { useI18n } from "@/platform/i18n/i18n"

/** What a Gems and the creatures it works with wrote to each other, as one line that opens. */
defineProps({ at: { type: Number, required: true }, count: { type: Number, required: true }, open: { type: Boolean, default: false } })
defineEmits(["toggle"])
const { t } = useI18n()
</script>
