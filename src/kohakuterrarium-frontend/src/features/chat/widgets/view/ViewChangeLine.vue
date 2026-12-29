<template>
  <!-- What a creature shows here since the last message, with Undo, until the person goes on by themselves. -->
  <div v-if="changed" class="kt-v2 kt-v2-panel shrink-0 px-4 py-2 flex items-start gap-3 kt-text-body leading-5" :class="floating ? FLOATS : 'kt-v2-line border-b'" role="status" data-test="view-change">
    <span class="i-carbon-view shrink-0 mt-0.5 text-warm-500" aria-hidden="true" />
    <p class="m-0 min-w-0 flex-1 break-words text-warm-700 dark:text-warm-200">{{ text }}</p>
    <button type="button" class="kt-tap-around shrink-0 border-none bg-transparent p-0 font-medium kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="view-change-undo" @click="changed.undo()">{{ t("viewChange.undo") }}</button>
    <button type="button" class="kt-tap-around shrink-0 border-none bg-transparent p-0 mt-0.5 text-warm-500 hover:text-warm-700 dark:hover:text-warm-300" :title="t('viewChange.close')" :aria-label="t('viewChange.close')" data-test="view-change-close" @click="changed.close()"><span class="i-carbon-close block kt-text-emphasis" /></button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { standing } from "./viewController.js"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  // The registry's entry of the view (`views.js`).
  view: { type: Object, required: true },
  // Whether it lies over the pages of a phone, at the foot of the screen.
  floating: { type: Boolean, default: false },
})

// Over the layers of a phone session, under dialogs and the sheet of what waits (2000).
const FLOATS = "fixed z-[1990] inset-x-3 bottom-[calc(0.75rem+env(safe-area-inset-bottom))] rounded-xl border border-solid border-warm-200 dark:border-warm-700 shadow-lg"

const { t } = useI18n()
const changed = computed(() => standing(props.view))
const text = computed(() =>
  Object.values(changed.value.lines)
    .map(({ key, what, who }) => t(key, { name: who, what }))
    .join(" "),
)
</script>
