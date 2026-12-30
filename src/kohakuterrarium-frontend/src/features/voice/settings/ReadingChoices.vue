<template>
  <div class="flex flex-col gap-3">
    <div :class="LINE">
      <div class="flex-1 basis-48 min-w-0">
        <div :class="NAME">{{ t("voiceModel.read") }}</div>
        <div :class="HINT">{{ t("voiceModel.readHint") }}</div>
      </div>
      <Segments :model-value="whatIsRead" :options="reads" :label="t('voiceModel.read')" test-id="voice-read" @update:model-value="whatIsRead = $event" />
    </div>
    <div v-if="any" :class="LINE">
      <div class="flex-1 basis-32 min-w-0">
        <div :class="NAME">{{ t("voiceModel.voice") }}</div>
        <div :class="HINT">{{ t("voiceModel.voiceHint") }}</div>
      </div>
      <el-select :model-value="readingVoice || USUAL" size="small" filterable class="!w-60 max-md:!w-full" :aria-label="t('voiceModel.voice')" data-test="voice-voice" @change="readingVoice = $event === USUAL ? '' : $event">
        <el-option :value="USUAL" :label="t('voiceModel.voiceUsual')" />
        <el-option v-for="one in listed" :key="one.id" :value="one.id" :label="one.label" />
      </el-select>
      <el-select v-model="readingRate" size="small" class="!w-20" :aria-label="t('voiceModel.rate')"><el-option v-for="rate in RATES" :key="rate" :value="rate" :label="`${rate}×`" /></el-select>
      <KButton size="sm" icon="i-carbon-volume-up" data-test="voice-try" @click="sample">{{ t("voiceModel.try") }}</KButton>
    </div>
    <p v-else class="m-0" :class="HINT">{{ t("voiceModel.noVoices") }}</p>
    <p v-if="readingProblem" class="m-0 kt-text-caption text-amber-shadow dark:text-amber-light" role="alert">{{ t("voice.readFailed", { error: readingProblem }) }}</p>
  </div>
</template>

<script setup>
import { computed, onMounted } from "vue"
import { ElOption, ElSelect } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import Segments from "@/design/choice/Segments.vue"
import { RATES, READS, readingRate, readingVoice, whatIsRead } from "@/features/voice/prefs"
import { readAloud, readingProblem } from "@/features/voice/reading/reader"
import { OF_PACKAGE, deviceVoices, findVoices, loadPackageVoices, packageVoices } from "@/features/voice/reading/voices"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Which answers are read aloud, by which voice of this device or of a package, and how fast. */
const LINE = "flex flex-wrap items-center gap-x-3 gap-y-2"
const NAME = "kt-text-body font-medium text-warm-800 dark:text-warm-100"
const HINT = "kt-text-caption text-warm-600 dark:text-warm-400"

/** What stands for no choice; the select shows an empty value as nothing. */
const USUAL = "usual"
const { t, locale } = useI18n()
const reads = computed(() => READS.map((id) => ({ id, label: t(`voiceModel.read.${id}`) })))
const language = (tag) => tag.toLowerCase().split("-")[0]
/** Those for the language of the page come first. */
const listed = computed(() => {
  const own = language(locale.value)
  const packages = packageVoices.value.map((one) => ({ id: OF_PACKAGE + one.selector, language: one.language || locale.value, label: [one.name, one.service].join(" · ") }))
  const device = deviceVoices.value.map((one) => ({ ...one, label: [one.name, one.language, one.away && t("voiceModel.voiceAway")].filter(Boolean).join(" · ") }))
  return [...packages, ...device].sort((a, b) => (language(b.language) === own) - (language(a.language) === own))
})
const any = computed(() => listed.value.length > 0)
const sample = () => readAloud({ key: "sample", text: t("voiceModel.sample"), atOnce: true })

onMounted(() => {
  findVoices()
  void loadPackageVoices()
})
useServerChanged(["settings", "packages"], loadPackageVoices)
</script>
