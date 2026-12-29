<template>
  <div class="shrink-0 flex items-center gap-1" :class="touch ? '-mr-1' : ''">
    <button type="button" :class="[ICON, panel ? ON : '']" :aria-pressed="panel" :title="t('gems.work.title')" :aria-label="t('gems.work.title')" data-test="gem-view-list" @click="$emit('panel')"><span class="i-carbon-list-checked" /></button>
    <button type="button" :class="[ICON, settings ? ON : '']" :aria-pressed="settings" :title="t('gems.page.settings')" :aria-label="t('gems.page.settings')" data-control="gem.settings" data-test="gem-view-settings" @click="$emit('settings')"><span class="i-carbon-settings" /></button>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** The two buttons at the top right of the page of a Gems: what it and the user share, and its settings. */
defineProps({
  // Which of them is shown.
  panel: { type: Boolean, default: false },
  settings: { type: Boolean, default: false },
  touch: { type: Boolean, default: false },
})
defineEmits(["panel", "settings"])

const ICON = "w-9 h-9 [@media(pointer:coarse)]:w-11 [@media(pointer:coarse)]:h-11 rounded-lg flex items-center justify-center kt-text-title text-warm-600 dark:text-warm-300 hover:bg-warm-300/50 dark:hover:bg-warm-700/50"
const ON = "!text-iolite dark:!text-iolite-light bg-iolite/10"

const { t } = useI18n()
</script>
