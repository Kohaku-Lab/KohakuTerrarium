<template>
  <div v-if="models.length || chosen" data-test="voice-browser" class="pb-2 mb-2 border-b border-warm-200 dark:border-warm-700">
    <h3 class="m-0 px-2 kt-text-caption font-medium text-warm-700 dark:text-warm-200">{{ t("voiceModel.browser") }}</h3>
    <p class="m-0 px-2 pt-0.5 pb-1.5 kt-text-caption text-warm-600 dark:text-warm-400">{{ t("voiceModel.browserHint") }}</p>
    <p v-if="missing" class="m-0 px-2 py-1 kt-text-caption break-words text-amber-shadow dark:text-amber-light" role="status" data-test="voice-browser-missing">{{ chosen.label }} — {{ t("voiceModel.browserMissing") }}</p>
    <button v-for="one in models" :key="one.selector" type="button" :class="ROW" :disabled="busy" :aria-pressed="chosen?.selector === one.selector" :data-test="`voice-browser-${one.selector}`" @click="$emit('choose', one)">
      <span class="flex-1 min-w-0">
        <span class="block kt-text-body break-words" :class="tone(chosen?.selector === one.selector)">{{ one.label }}</span>
        <span v-if="one.description" class="block kt-text-caption text-warm-600 dark:text-warm-400 break-words">{{ one.description }}</span>
      </span>
      <span v-if="chosen?.selector === one.selector" :class="CHOSEN" aria-hidden="true" />
    </button>
    <button v-if="!mayChange || chosen" type="button" :class="ROW" :aria-pressed="!chosen" :disabled="busy || !chosen" data-test="voice-browser-server" @click="$emit('choose', null)">
      <span class="flex-1 min-w-0">
        <span class="block kt-text-body" :class="tone(!chosen)">{{ t(chosen ? "voice.failed.useKt" : "voiceModel.browserServer") }}</span>
        <span class="block kt-text-caption text-warm-600 dark:text-warm-400 break-words">{{ serverName || t("voiceModel.nothing") }}</span>
      </span>
      <span v-if="!chosen" :class="CHOSEN" aria-hidden="true" />
    </button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { browserRecognizers } from "@/features/voice/recognizers"
import { clientChosen as chosen } from "@/features/voice/hearing/client"
import { useI18n } from "@/platform/i18n/i18n"

defineEmits(["choose"])
defineProps({ serverName: String, busy: Boolean, mayChange: Boolean })
const ROW = "w-full min-h-9 max-md:min-h-11 px-2 py-1 flex items-center gap-2 rounded-md text-left hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-60"
const CHOSEN = "i-carbon-checkmark shrink-0 text-iolite dark:text-iolite-light"
const { t } = useI18n()
const models = computed(() => browserRecognizers.list())
const missing = computed(() => !!chosen.value && !models.value.some((one) => one.selector === chosen.value.selector))
const tone = (on) => (on ? "font-medium text-iolite dark:text-iolite-light" : "text-warm-800 dark:text-warm-100")
</script>
