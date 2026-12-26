<template>
  <SettingsRow v-if="settings" :title="t('voiceModel.title')" :hint="t('voiceModel.hint')" :status="problem" tone="warn" data-place="voice">
    <PickerPill :open="open" :label="shown" :heard-as="`${t('voiceModel.model')}: ${shown}`" @open="open = true" />
    <el-drawer v-model="open" :title="t('voiceModel.title')" :direction="isCompact ? 'btt' : 'rtl'" :size="isCompact ? '85%' : 'min(520px, 90%)'" append-to-body data-test="voice-drawer">
      <div class="flex flex-col gap-5">
        <section>
          <h2 class="m-0 px-2 pb-1 kt-text-emphasis font-semibold text-warm-800 dark:text-warm-100">{{ t("voiceModel.model") }}</h2>
          <VoiceChoices :all="all" />
        </section>
        <section :class="PART"><VoiceWords :words="settings.words" :save="all.saveWords" /></section>
        <section :class="PART"><SpokenLanguage /></section>
        <section :class="PART"><ReadingChoices /></section>
      </div>
    </el-drawer>
  </SettingsRow>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElDrawer } from "element-plus"

import SettingsRow from "@/design/settings/SettingsRow.vue"
import PickerPill from "@/features/settings/models/use/PickerPill.vue"
import ReadingChoices from "@/features/voice/settings/ReadingChoices.vue"
import SpokenLanguage from "@/features/voice/settings/SpokenLanguage.vue"
import VoiceChoices from "@/features/voice/settings/VoiceChoices.vue"
import VoiceWords from "@/features/voice/settings/VoiceWords.vue"
import { choiceWanted } from "@/features/voice/hearing/model"
import { useVoiceSettings } from "@/features/voice/settings/useVoiceSettings"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** Speaking to KT and being read to: the model, the words, the language and the voice. */
const emit = defineEmits(["settled"]) // it is known whether the row is there
const PART = "px-2 pt-4 border-0 border-t border-solid border-warm-200 dark:border-warm-700"
const { t } = useI18n()
const { isCompact } = useDensity()
const all = useVoiceSettings()
const settings = all.settings
const open = ref(false)
watch(all.settled, () => emit("settled"))
// Whoever was led here from a message box wants to choose.
watch(
  () => settings.value && choiceWanted.value,
  (wanted) => {
    if (!wanted) return
    choiceWanted.value = false
    open.value = true
  },
  { immediate: true },
)

const found = (selector) => settings.value.models.find((one) => one.selector === selector)
const shown = computed(() => {
  const selector = settings.value.model || settings.value.usual
  return found(selector)?.name || selector || t("voiceModel.nothing")
})
const problem = computed(() => (settings.value.model && !found(settings.value.model)?.available ? t("voiceModel.locked") : ""))
</script>
