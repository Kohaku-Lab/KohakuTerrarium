<template>
  <button v-if="chosen && icon" type="button" class="items-center justify-center kt-text-title text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" :title="t('density.backToPhone')" :aria-label="t('density.backToPhone')" data-test="phone-layout-return-icon" @click="setOverride('auto')"><span class="i-carbon-mobile" /></button>
  <div v-else-if="chosen" class="shrink-0 min-h-11 flex items-center gap-2 pl-3 pr-1 border-0 border-b border-solid border-warm-200 dark:border-warm-700 bg-iolite/10 kt-text-body text-warm-700 dark:text-warm-200" role="status" data-test="phone-layout-return">
    <span class="shrink-0" :class="isCompact ? 'i-carbon-mobile' : 'i-carbon-screen'" />
    <span v-if="!isCompact" class="flex-1 min-w-0 truncate">{{ t("density.desktopOn") }}</span>
    <button type="button" class="h-11 font-medium text-iolite dark:text-iolite-light" :class="isCompact ? 'flex-1 min-w-0 truncate text-left' : 'shrink-0 px-3'" @click="setOverride('auto')">{{ t("density.backToPhone") }}</button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The way back to the phone layout, shown while the desktop's or the tablet's was chosen for a phone-sized window; with `icon` only a button. */
defineProps({ icon: { type: Boolean, default: false } })

const { t } = useI18n()
const { override, isCompact, columns, viewportDensity, phoneByItself, setOverride } = useDensity()
const chosen = computed(() => {
  if (isCompact.value) return override.value === "tablet" && columns.value === 2 && phoneByItself.value
  return override.value !== "auto" && viewportDensity.value === "compact"
})
</script>
