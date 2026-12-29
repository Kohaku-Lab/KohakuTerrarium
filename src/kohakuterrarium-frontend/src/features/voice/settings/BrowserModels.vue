<template>
  <div v-if="models.length || chosen" class="min-w-0" data-test="voice-browser">
    <SettingsRow :title="t('voiceModel.browser')" :hint="t('voiceModel.browserHint')" />
    <div role="group" :aria-label="t('voiceModel.browser')" class="px-2 pb-2 flex flex-col">
      <button type="button" :class="ROW" :aria-pressed="!chosen" data-test="voice-browser-server" @click="clearClient()">
        <span class="flex-1 min-w-0">
          <span class="block kt-text-body" :class="tone(!chosen)">{{ t("voiceModel.browserServer") }}</span>
          <span class="block kt-text-caption text-warm-600 dark:text-warm-400 break-words">{{ serverName }}</span>
        </span>
        <span v-if="!chosen" :class="CHOSEN" aria-hidden="true" />
      </button>
      <button v-for="one in models" :key="one.selector" type="button" :class="ROW" :aria-pressed="chosen?.selector === one.selector" :data-test="`voice-browser-${one.selector}`" @click="chooseClient(one)">
        <span class="flex-1 min-w-0">
          <span class="block kt-text-body break-words" :class="tone(chosen?.selector === one.selector)">{{ one.label }}</span>
          <span v-if="one.description" class="block kt-text-caption text-warm-600 dark:text-warm-400 break-words">{{ one.description }}</span>
        </span>
        <span v-if="chosen?.selector === one.selector" :class="CHOSEN" aria-hidden="true" />
      </button>
      <div v-if="missing" class="mx-1 mt-1 px-2 py-1.5 flex items-start gap-2 rounded-md bg-amber/10 border border-amber/30 kt-text-caption text-amber-shadow dark:text-amber-light" role="status" data-test="voice-browser-missing">
        <span class="i-carbon-warning shrink-0" aria-hidden="true" />
        <span class="flex-1 min-w-0 break-words">{{ chosen.label }} — {{ t("voiceModel.browserMissing") }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import SettingsRow from "@/design/settings/SettingsRow.vue"
import { browserRecognizers } from "@/features/voice/recognizers"
import { chooseClient, clearClient, clientChosen } from "@/features/voice/hearing/client"
import { useI18n } from "@/platform/i18n/i18n"

/** The models that run in this browser: chosen here for this account and this browser alone. */
const props = defineProps({
  all: { type: Object, required: true }, // of `useVoiceSettings`
})

const ROW = "w-full min-h-9 max-md:min-h-11 px-2 py-1 flex items-center gap-2 rounded-md text-left hover:bg-warm-200/60 dark:hover:bg-warm-800"
const CHOSEN = "i-carbon-checkmark shrink-0 text-iolite dark:text-iolite-light"

const { t } = useI18n()
const chosen = clientChosen
const models = computed(() => browserRecognizers.list())
const missing = computed(() => !!chosen.value && !models.value.some((one) => one.selector === chosen.value.selector))
const serverName = computed(() => {
  const settings = props.all.settings.value
  if (!settings) return ""
  const selector = settings.model || settings.usual
  return settings.models.find((one) => one.selector === selector)?.name || selector || t("voiceModel.nothing")
})
const tone = (on) => (on ? "font-medium text-iolite dark:text-iolite-light" : "text-warm-800 dark:text-warm-100")
</script>
