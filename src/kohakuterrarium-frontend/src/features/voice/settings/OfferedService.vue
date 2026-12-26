<template>
  <div :data-test="`voice-offered-${service.name}`">
    <button v-if="!open" type="button" class="w-full min-h-9 max-md:min-h-11 px-2 flex items-center gap-2 rounded-md text-left kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" @click="open = true"><span class="i-carbon-password text-warm-500" aria-hidden="true" />{{ t("voiceModel.offered", { service: service.title }) }}</button>
    <form v-else class="px-2 py-1.5 flex flex-wrap items-center gap-2" @submit.prevent="save">
      <SecretInput v-model="key" small revealable class="!flex-1 !basis-48" :aria-label="t('voiceModel.offered', { service: service.title })" :placeholder="service.title" />
      <KButton size="sm" variant="primary" type="submit" :disabled="busy || !key.trim()">{{ t("voiceModel.saveKey") }}</KButton>
      <KButton size="sm" variant="ghost" @click="close">{{ t("common.cancel") }}</KButton>
      <a class="basis-full kt-text-caption text-iolite dark:text-iolite-light hover:underline" :href="service.key_page" target="_blank" rel="noopener noreferrer">{{ t("voiceModel.getKey") }}</a>
    </form>
  </div>
</template>

<script setup>
import { ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SecretInput from "@/design/settings/SecretInput.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** A service for speech that needs only a key; it becomes a provider with it. */
const props = defineProps({
  service: { type: Object, required: true },
  busy: { type: Boolean, default: false },
  add: { type: Function, required: true },
})
const { t } = useI18n()
const open = ref(false)
const key = ref("")

function close() {
  key.value = ""
  open.value = false
}
async function save() {
  if (await props.add(props.service.name, key.value)) close()
}
</script>
