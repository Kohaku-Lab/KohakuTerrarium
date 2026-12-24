<template>
  <div class="shrink-0 flex items-center gap-2 px-3 min-h-9 kt-text-body text-warm-700 dark:text-warm-200 bg-iolite/10" role="status" data-test="pointing-bar">
    <span class="i-carbon-touch-1 shrink-0 text-iolite dark:text-iolite-light" aria-hidden="true" />
    <span class="flex-1 min-w-0 py-1.5">{{ hint }}</span>
    <button type="button" class="shrink-0 h-7 px-2 rounded text-iolite dark:text-iolite-light hover:underline [@media(pointer:coarse)]:h-11 [@media(pointer:coarse)]:px-3" data-test="pointing-cancel" @click="$emit('cancel')">{{ t("common.cancel") }}</button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** Says how to point at a place in what is open, while the canvas waits for it. */
const props = defineProps({
  // "lines", or the kind of the pearl.
  kind: { type: String, required: true },
})
defineEmits(["cancel"])

const { t } = useI18n()
const { isCompact } = useDensity()
const hint = computed(() => {
  if (isCompact.value) return t("pearl.point.tap")
  if (props.kind === "lines") return t("pearl.point.clickLines")
  return t(props.kind === "doc" ? "pearl.point.click" : "pearl.point.clickArea")
})
</script>
