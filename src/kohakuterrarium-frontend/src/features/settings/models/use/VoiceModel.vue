<template>
  <SettingsRow v-if="settings" :title="t('voiceModel.model')" :hint="t('voiceModel.modelHint')" :status="problem" tone="warn" data-place="voice-model">
    <PickerPill :open="open" :label="shown" :heard-as="`${t('voiceModel.model')}: ${shown}`" @open="open = true" />
    <el-drawer v-model="open" :title="t('voiceModel.model')" :direction="isCompact ? 'btt' : 'rtl'" :size="isCompact ? '85%' : 'min(520px, 90%)'" append-to-body data-test="voice-drawer">
      <VoiceChoices :all="all" />
    </el-drawer>
  </SettingsRow>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElDrawer } from "element-plus"

import SettingsRow from "@/design/settings/SettingsRow.vue"
import PickerPill from "@/features/settings/models/use/PickerPill.vue"
import VoiceChoices from "@/features/voice/settings/VoiceChoices.vue"
import { choiceWanted } from "@/features/voice/hearing/model"
import { useVoiceSettings } from "@/features/voice/settings/useVoiceSettings"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The model that writes down what people say to this KT. */
const emit = defineEmits(["settled"]) // it is known whether the row is there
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
