<template>
  <div class="flex flex-col min-w-0" data-test="voice-choices">
    <p v-if="all.error.value" class="m-0 px-2 pb-2 kt-text-caption text-coral-shadow dark:text-coral-light break-words" role="alert" data-test="voice-error">{{ t("voiceModel.failed", { error: all.error.value }) }}</p>
    <div role="group" :aria-label="t('voiceModel.model')" class="flex flex-col">
      <BrowserModels @choose="chooseInBrowser" :server-name="nameOf(settings.model || settings.usual) || ''" :may-change="mayChange" :busy="busy" />
      <template v-if="mayChange">
        <button v-if="!clientChosen || settings.model" type="button" :class="ROW" :aria-pressed="selected === null" :disabled="busy" data-test="voice-follow" @click="chooseOnServer(null)">
          <span class="flex-1 min-w-0">
            <span class="block kt-text-body" :class="tone(selected === null)">{{ t("voiceModel.usual") }}</span>
            <span class="block kt-text-caption text-warm-600 dark:text-warm-400 break-words">{{ nameOf(settings.usual) || t("voiceModel.nothing") }}</span>
          </span>
          <span v-if="selected === null" :class="CHOSEN" aria-hidden="true" />
        </button>

        <template v-if="settings.local.length">
          <h3 :class="HEAD">{{ t("voiceModel.here") }}</h3>
          <p :class="HINT">{{ t("voiceModel.hereHint") }}</p>
          <LocalModel v-for="one in here" :key="one.id" :one="one" :chosen="one.selector === selected" :busy="busy" :may-change="mayChange" @choose="chooseOnServer(one.selector)" @download="all.download(one.id)" @stop="all.stopDownload(one.id)" @remove="all.deleteLocal(one.id)" />
        </template>

        <h3 :class="HEAD">{{ t("settings.tabs.providers") }}</h3>
        <p :class="HINT" data-test="voice-names-go">{{ t("voiceModel.cloudHint") }}</p>
        <div v-for="one in shown" :key="one.selector" class="flex items-center">
          <button type="button" :class="ROW" :aria-pressed="one.selector === selected" :disabled="busy" :data-test="`voice-${one.selector}`" @click="use(one)">
            <span class="flex-1 min-w-0 flex flex-wrap items-baseline gap-x-2">
              <span class="kt-text-body break-words" :class="tone(one.selector === selected)">{{ one.name }}</span>
              <span class="kt-text-caption text-warm-500 break-words">{{ about(one) }}</span>
            </span>
            <span v-if="one.selector === selected" :class="CHOSEN" aria-hidden="true" />
          </button>
          <button v-if="one.own" type="button" class="shrink-0 w-9 h-9 max-md:w-11 max-md:h-11 flex items-center justify-center rounded-md text-warm-500 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('voiceModel.remove', { model: one.name })" :aria-label="t('voiceModel.remove', { model: one.name })" :disabled="busy" @click="all.removeModel(one)"><span class="i-carbon-trash-can" /></button>
        </div>
        <OfferedService v-for="one in settings.offered" :key="one.name" :service="one" :busy="busy" :add="all.addService" />
        <button v-if="locked && !unfolded" type="button" :class="[ROW, 'text-warm-600 dark:text-warm-300 kt-text-body']" data-test="voice-locked" @click="unfolded = true"><span class="i-carbon-chevron-down text-warm-500" aria-hidden="true" />{{ t("voiceModel.more", { count: locked }) }}</button>
        <AddVoiceModel :providers="settings.providers" :busy="busy" :add="all.addModel" />
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import AddVoiceModel from "@/features/voice/settings/AddVoiceModel.vue"
import BrowserModels from "@/features/voice/settings/BrowserModels.vue"
import LocalModel from "@/features/voice/settings/LocalModel.vue"
import OfferedService from "@/features/voice/settings/OfferedService.vue"
import { chooseClient, clearClient, clientChosen } from "@/features/voice/hearing/client"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { openSettingsSection } from "@/state/settings/settingsNav"

/** The models that write down what is said: those for the computer of KT with their downloads, and those of services. */
const props = defineProps({
  all: { type: Object, required: true }, // of `useVoiceSettings`
})

const ROW = "w-full min-h-9 max-md:min-h-11 px-2 py-1 flex items-center gap-2 rounded-md text-left hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-60"
const HEAD = "m-0 px-2 pt-4 kt-text-caption font-medium text-warm-700 dark:text-warm-200"
const HINT = "m-0 px-2 pt-0.5 pb-1.5 kt-text-caption text-warm-600 dark:text-warm-400"
const CHOSEN = "i-carbon-checkmark shrink-0 text-iolite dark:text-iolite-light"

const { t, locale } = useI18n()
const auth = useAuthStore()
const mayChange = computed(() => auth.mayChangeHost)
const settings = computed(() => props.all.settings.value)
const selected = computed(() => clientChosen.value?.selector || settings.value.model || null)
const busy = computed(() => props.all.busy.value)
const unfolded = ref(false)

/** Those made for the language of the page come first, then those for many. */
const fit = (one) => (one.languages.includes(locale.value) && locale.value !== "en" ? 2 : one.languages.length ? 0 : 1)
const here = computed(() => [...settings.value.local].sort((a, b) => fit(b) - fit(a)))
/** Services without a key that have a row of their own to paste one. */
const offered = computed(() => new Set(mayChange.value ? settings.value.offered.map((one) => one.name) : []))
const others = computed(() => settings.value.models.filter((one) => one.kind !== "here" && !(offered.value.has(one.provider) && !usable(one))))
const usable = (one) => one.available || one.own || one.selector === settings.value.model
const locked = computed(() => others.value.filter((one) => !usable(one)).length)
const shown = computed(() => others.value.filter((one) => unfolded.value || usable(one)))
const nameOf = (selector) => settings.value.models.find((one) => one.selector === selector)?.name || selector
const tone = (chosen) => (chosen ? "font-medium text-iolite dark:text-iolite-light" : "text-warm-800 dark:text-warm-100")
const price = (one) => one.price_per_hour != null && t("voiceModel.price", { price: `$${one.price_per_hour}` })
const about = (one) => [one.provider_title, one.note, price(one), !one.available && t("voiceModel.needsKey")].filter(Boolean).join(" · ")

function use(one) {
  if (!one.available) return openSettingsSection("providers")
  return chooseOnServer(one.selector)
}

function chooseInBrowser(one) {
  const saved = one ? chooseClient(one) : clearClient()
  props.all.error.value = saved ? "" : t("voiceModel.browserSaveFailed")
}

/** A model of KT hears again: the browser is no longer the one that chooses. */
async function chooseOnServer(selector) {
  if (await props.all.choose(selector)) chooseInBrowser(null)
}
</script>
