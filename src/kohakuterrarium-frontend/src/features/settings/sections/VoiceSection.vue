<template>
  <SectionShell :title="t('voiceModel.title')" :hint="t('voiceModel.hint')" bare>
    <div v-if="settings" class="flex flex-col gap-6" data-test="voice-section">
      <SettingsGroup data-place="voice" :title="t('voiceModel.speaking')">
        <SettingsRow :title="t('voiceModel.model')" :hint="t(auth.mayChangeHost ? 'voiceModel.modelHint' : 'voiceModel.modelOfHost')" :status="goesOut ? t('voiceModel.cloudHint') : ''">
          <PickerPill v-if="auth.mayChangeHost" :label="shown" :heard-as="`${t('voiceModel.model')}: ${shown}`" @open="chooseModel" />
          <span v-else class="kt-text-body text-warm-700 dark:text-warm-200" data-test="voice-model-shown">{{ shown }}</span>
        </SettingsRow>
        <BrowserModels :all="all" />
        <div class="px-4 py-3"><SpokenLanguage /></div>
        <div class="px-4 py-3"><VoiceWords :words="settings.words" :save="all.saveWords" /></div>
      </SettingsGroup>
      <SettingsGroup data-place="voice-reading" :title="t('voiceModel.listening')">
        <div class="px-4 py-3"><ReadingChoices /></div>
      </SettingsGroup>
      <SettingsGroup data-place="voice-talk" :title="t('voiceModel.talk')">
        <SettingsRow data-test="voice-talk" :title="t('voiceModel.talkButton')" :hint="t('voiceModel.talkHint')" inline><el-switch v-model="talkOffered" :aria-label="t('voiceModel.talkButton')" /></SettingsRow>
        <SettingsRow data-test="voice-pause" :title="t('voiceModel.pause')" :hint="t('voiceModel.pauseHint')">
          <Segments v-model="pauseThatEnds" :options="pauses" :label="t('voiceModel.pause')" />
        </SettingsRow>
      </SettingsGroup>
    </div>
  </SectionShell>
</template>

<script setup>
import { computed } from "vue"
import { ElSwitch } from "element-plus"

import Segments from "@/design/choice/Segments.vue"
import SectionShell from "@/design/settings/SectionShell.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import PickerPill from "@/features/settings/models/use/PickerPill.vue"
import { clientChosen } from "@/features/voice/hearing/client"
import { chooseModel } from "@/features/voice/hearing/model"
import { PAUSES, pauseThatEnds, talkOffered } from "@/features/voice/prefs"
import BrowserModels from "@/features/voice/settings/BrowserModels.vue"
import ReadingChoices from "@/features/voice/settings/ReadingChoices.vue"
import SpokenLanguage from "@/features/voice/settings/SpokenLanguage.vue"
import VoiceWords from "@/features/voice/settings/VoiceWords.vue"
import { useVoiceSettings } from "@/features/voice/settings/useVoiceSettings"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** Settings → Voice: speaking to KT and being read to, as each account has it for itself. */
const { t } = useI18n()
const auth = useAuthStore()
const all = useVoiceSettings()
const settings = all.settings
const now = computed(() => settings.value.models.find((one) => one.selector === (settings.value.model || settings.value.usual)))
const shown = computed(() => clientChosen.value?.label || now.value?.name || settings.value.model || t("voiceModel.nothing"))
const pauses = computed(() => PAUSES.map((id, i) => ({ id, label: t(`voiceModel.pause.${["short", "medium", "long"][i]}`) })))
/** Whether recordings leave the computer of KT, with the names. */
const goesOut = computed(() => !clientChosen.value && !!now.value && now.value.kind !== "here")
</script>
