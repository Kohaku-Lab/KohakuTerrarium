<template>
  <p class="m-0 flex items-baseline gap-1.5 kt-text-caption text-warm-600 dark:text-warm-300" role="status" data-test="new-gone"><span class="i-carbon-information shrink-0 self-center" aria-hidden="true" />{{ text }}</p>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"
import { baseName } from "@/state/sessions/saved/historyRows"

/** What was to be started is not there any more, and which one is chosen in its place. */
const props = defineProps({
  path: { type: String, required: true },
  /** What is chosen now. */
  now: { type: String, default: "" },
})
const { t } = useI18n()
const text = computed(() => {
  const name = baseName(props.path)
  const other = props.now !== props.path && baseName(props.now)
  return other ? t("lab.new.goneNow", { name, other }) : t("lab.new.gone", { name })
})
</script>
