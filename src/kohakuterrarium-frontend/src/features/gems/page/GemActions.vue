<template>
  <div class="shrink-0 flex items-center gap-1" :class="touch ? '-mr-1' : ''">
    <button type="button" :class="[ICON, 'relative', panel ? ON : '']" :aria-pressed="panel" :title="says" :aria-label="says" data-test="gem-view-list" @click="$emit('panel')">
      <span class="i-carbon-list-checked" /><span v-if="waits" class="absolute right-0.5 top-0.5 min-w-4 h-4 px-1 rounded-full bg-amber-shadow text-white kt-text-micro leading-4 font-bold text-center" data-test="gem-waits">{{ waits }}</span>
    </button>
    <button type="button" :class="[ICON, 'relative', settings ? ON : '']" :aria-pressed="settings" :title="settingsSay" :aria-label="settingsSay" data-control="gem.settings" data-test="gem-view-settings" @click="$emit('settings')"><span class="i-carbon-settings" /><span v-if="unsaved && !settings" class="absolute right-1.5 top-1.5 [@media(pointer:coarse)]:right-2.5 [@media(pointer:coarse)]:top-2.5 w-2 h-2 rounded-full bg-iolite-mark dark:bg-iolite-light" data-test="gem-unsaved" /></button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** The two buttons at the top right of the page of a Gems: what it and the user share, and its settings. */
const props = defineProps({
  // Which of them is shown.
  panel: { type: Boolean, default: false },
  settings: { type: Boolean, default: false },
  // Whether something is changed there and not saved.
  unsaved: { type: Boolean, default: false },
  // How many decisions wait for the user.
  waits: { type: Number, default: 0 },
  touch: { type: Boolean, default: false },
})
defineEmits(["panel", "settings"])

const ICON = "w-9 h-9 [@media(pointer:coarse)]:w-11 [@media(pointer:coarse)]:h-11 rounded-lg flex items-center justify-center kt-text-title text-warm-600 dark:text-warm-300 hover:bg-warm-300/50 dark:hover:bg-warm-700/50"
const ON = "!text-iolite dark:!text-iolite-light bg-iolite/10"

const { t } = useI18n()
const settingsSay = computed(() => (props.unsaved ? `${t("gems.page.settings")} · ${t("editor.tab.unsaved")}` : t("gems.page.settings")))
const says = computed(() => (props.waits ? `${t("gems.page.panel")} · ${t("touch.waiting.open", { n: props.waits })}` : t("gems.page.panel")))
</script>
