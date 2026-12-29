<template>
  <div v-if="fresh" class="flex items-center gap-3 kt-text-caption text-iolite dark:text-iolite-light" data-test="gem-new"><span class="flex-1 h-px bg-iolite/40" />{{ t("gems.stream.new") }}<span class="flex-1 h-px bg-iolite/40" /></div>
  <h2 v-else class="first-letter:uppercase m-0 pt-2 text-center kt-text-caption font-normal text-warm-600 dark:text-warm-400" data-test="gem-day">{{ day }}</h2>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** What divides the stream of a Gems: a day, or the line above what its user has not seen. */
defineProps({ day: { type: String, default: "" }, fresh: { type: Boolean, default: false } })
const { t } = useI18n()
</script>
