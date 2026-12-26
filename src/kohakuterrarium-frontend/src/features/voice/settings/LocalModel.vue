<template>
  <div class="px-2 py-1.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-md" :class="ready && 'hover:bg-warm-200/60 dark:hover:bg-warm-800'" :data-test="`voice-here-${one.id}`">
    <component :is="ready ? 'button' : 'div'" :type="ready ? 'button' : undefined" class="flex-1 basis-52 min-w-0 min-h-8 text-left bg-transparent border-0 p-0" :aria-pressed="ready ? chosen : undefined" :disabled="ready ? busy : undefined" @click="ready && $emit('choose')">
      <span class="block kt-text-body" :class="chosen ? 'font-medium text-iolite dark:text-iolite-light' : 'text-warm-800 dark:text-warm-100'">{{ one.name }}<span v-if="chosen" class="i-carbon-checkmark inline-block align-middle ml-1.5" aria-hidden="true" /></span>
      <span class="block kt-text-caption text-warm-600 dark:text-warm-400 break-words">{{ about }}</span>
    </component>
    <a class="shrink-0 kt-text-caption text-warm-500 hover:underline" :href="one.page" target="_blank" rel="noopener noreferrer">{{ one.licence }}</a>
    <template v-if="mayChange">
      <KButton v-if="fetching" size="sm" variant="ghost" @click="$emit('stop')">{{ t("voiceModel.stop") }}</KButton>
      <button v-else-if="ready" type="button" class="shrink-0 w-8 h-8 max-md:w-11 max-md:h-11 flex items-center justify-center rounded-md text-warm-500 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('voiceModel.delete', { model: one.name })" :aria-label="t('voiceModel.delete', { model: one.name })" :disabled="busy" @click="$emit('remove')"><span class="i-carbon-trash-can" /></button>
      <KButton v-else size="sm" :disabled="busy" data-test="voice-download" @click="$emit('download')">{{ one.done ? t("voiceModel.resume") : t("voiceModel.download", { size: formatBytes(one.size) }) }}</KButton>
    </template>
    <div v-if="fetching || (one.done && !ready)" class="basis-full flex items-center gap-2">
      <div class="flex-1 h-1 rounded-full overflow-hidden bg-warm-200 dark:bg-warm-700" role="progressbar" :aria-valuenow="percent" aria-valuemin="0" aria-valuemax="100" :aria-label="one.name"><div class="h-full bg-iolite" :style="{ width: `${percent}%` }" /></div>
      <span class="kt-text-caption text-warm-500 tabular-nums">{{ t("voiceModel.downloading", { done: formatBytes(one.done), size: formatBytes(one.size) }) }}</span>
    </div>
    <p v-if="one.fault" class="m-0 basis-full kt-text-caption text-coral-shadow dark:text-coral-light break-words" role="alert">{{ t("voiceModel.downloadFailed", { error: one.fault }) }}</p>
  </div>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import { formatBytes } from "@/design/format/bytes"
import { LOCALE_DISPLAY_NAMES } from "@/platform/i18n/locale"
import { useI18n } from "@/platform/i18n/i18n"

/** A model that hears on the computer of KT: how large it is, its licence, and fetching or deleting it. */
const props = defineProps({
  one: { type: Object, required: true },
  chosen: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
  mayChange: { type: Boolean, default: true },
})
defineEmits(["choose", "download", "stop", "remove"])

const { t } = useI18n()
const ready = computed(() => props.one.status === "ready")
const fetching = computed(() => props.one.status === "fetching")
const percent = computed(() => Math.min(100, Math.floor((props.one.done / props.one.size) * 100)))
const languages = computed(() => {
  const names = props.one.languages.map((tag) => LOCALE_DISPLAY_NAMES[tag] || tag)
  return names.length ? t("voiceModel.for", { languages: names.join(t("voice.say.comma")) }) : t("voiceModel.manyLanguages")
})
const about = computed(() => [props.one.maker, languages.value, t("voiceModel.memory", { memory: formatBytes(props.one.memory) })].join(" · "))
</script>
