<template>
  <div class="flex items-center gap-3 max-sm:flex-wrap">
    <div class="flex-1 min-w-48 flex flex-col gap-1.5" data-test="gem-app-stays">
      <span :class="LABEL">{{ t("gems.stay.title") }}</span>
      <span :class="HINT">{{ t(`gems.stay.${way}`) }}</span>
    </div>
    <button v-if="way === 'window' && !offers" type="button" class="h-9 px-3 rounded-lg shrink-0 kt-text-body text-warm-700 dark:text-warm-200 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" data-test="gem-quit-app" @click="quitApp(t('gems.stay.askQuit'))">{{ t("gems.stay.quit") }}</button>
  </div>
  <label v-if="way === 'tray' && offers && startsAlone === false" class="kt-v2-card -mt-1.5 min-h-11 px-3 py-1.5 flex items-center gap-2.5 cursor-pointer">
    <span class="i-carbon-power shrink-0 text-warm-500" />
    <span class="flex-1 min-w-0">
      <span class="block kt-text-body text-warm-800 dark:text-warm-100">{{ t("gems.stay.withComputer") }}</span>
      <span class="block" :class="HINT">{{ t("gems.stay.withComputerHint") }}</span>
    </span>
    <el-switch v-model="wanted" data-test="gem-with-computer" />
  </label>
</template>

<script setup>
import { onMounted, ref } from "vue"

import { HINT, LABEL } from "@/features/gems/setup/words"
import { getAutostart, quitApp } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"

/** How KT goes on when its window closes, with a way to quit it, and, for a new Gem, the offer to start it with the computer. */
defineProps({
  // `tray` or `window`, as `useStays` tells it.
  way: { type: String, required: true },
  offers: { type: Boolean, default: false },
})
const wanted = defineModel({ type: Boolean, default: false })

const { t } = useI18n()
// `null` until the app has said it, and where it cannot.
const startsAlone = ref(null)
onMounted(async () => (startsAlone.value = await getAutostart()))
</script>
