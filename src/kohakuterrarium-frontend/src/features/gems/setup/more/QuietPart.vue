<template>
  <div class="flex flex-col gap-4">
    <div v-if="stickersHere()?.stickers.length" class="flex flex-col gap-1.5">
      <label class="flex items-center gap-2 cursor-pointer"
        ><span :class="[LABEL, 'flex-1']">{{ t("stickers.gems") }}</span
        ><el-switch v-model="draft.settings.stickers" data-test="gem-stickers"
      /></label>
      <span :class="HINT">{{ t("stickers.gemsHint") }}</span>
    </div>
    <div class="flex flex-col gap-1.5">
      <label class="flex items-center gap-2 cursor-pointer"
        ><span :class="[LABEL, 'flex-1']">{{ t("gems.tell.quiet") }}</span
        ><el-switch :model-value="hasQuiet" data-test="gem-quiet" @change="setQuiet"
      /></label>
      <div v-if="hasQuiet" class="flex items-center gap-2 kt-text-body text-warm-600 dark:text-warm-400">
        <input v-for="key in ['quiet_from', 'quiet_to']" :key="key" type="time" class="kt-v2-card kt-v2-b h-9 px-2 border dark:[color-scheme:dark] font-mono kt-text-body text-warm-800 dark:text-warm-100" :class="key === 'quiet_to' ? 'order-2' : ''" :value="draft.settings[key]" :aria-label="t(`gems.tell.${key}`)" :data-test="`gem-${key}`" @change="setTime(key, $event.target.value)" />
        <span class="order-1">–</span>
      </div>
      <span :class="HINT">{{ t(hasQuiet ? "gems.tell.quietHint" : "gems.tell.noQuietHint") }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted } from "vue"

import { NO_QUIET, QUIET } from "@/features/gems/model/draft"
import { HINT, LABEL } from "@/features/gems/setup/words"
import { loadStickers, stickersHere } from "@/features/stickers/store"
import { useI18n } from "@/platform/i18n/i18n"

/** Whether its answers in a chat may carry stickers, and when a result does not ring. */
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
onMounted(loadStickers)
const hasQuiet = computed(() => draft.value.settings.quiet_from !== draft.value.settings.quiet_to)

function setQuiet(on) {
  Object.assign(draft.value.settings, on ? QUIET : { quiet_from: NO_QUIET, quiet_to: NO_QUIET })
}

function setTime(key, value) {
  if (value) draft.value.settings[key] = value
}
</script>
