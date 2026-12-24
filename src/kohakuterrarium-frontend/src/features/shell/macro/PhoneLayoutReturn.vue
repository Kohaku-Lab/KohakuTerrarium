<template>
  <div v-if="forced" class="shrink-0 min-h-11 flex items-center gap-2 pl-3 pr-1 border-0 border-b border-solid border-warm-200 dark:border-warm-700 bg-iolite/10 kt-text-body text-warm-700 dark:text-warm-200" role="status" data-test="phone-layout-return">
    <span class="i-carbon-screen shrink-0" />
    <span class="flex-1 min-w-0 truncate">{{ t("density.desktopOn") }}</span>
    <button type="button" class="shrink-0 h-11 px-3 font-medium text-iolite dark:text-iolite-light" @click="setOverride('auto')">{{ t("density.backToPhone") }}</button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The way back to the phone layout, shown while a phone-sized window is pinned to the desktop one. */
const { t } = useI18n()
const { override, viewportDensity, setOverride } = useDensity()
const forced = computed(() => override.value !== "auto" && viewportDensity.value === "compact")
</script>
