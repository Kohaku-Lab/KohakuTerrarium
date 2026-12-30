<template>
  <SettingsRow v-if="settings" :title="t('voiceModel.model')" :hint="hint" :status="status" :tone="missing || locked ? 'warn' : 'muted'" data-place="voice-model">
    <PickerPill v-if="auth.mayChangeHost || clientChosen || browsers.length" :open="open" :label="shown" :heard-as="`${t('voiceModel.model')}: ${shown}`" @open="open = true" />
    <span v-else class="kt-text-body text-warm-700 dark:text-warm-200" data-test="voice-model-shown">{{ shown }}</span>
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
import { useAuthStore } from "@/platform/hosts/auth"
import { browserRecognizers } from "@/features/voice/recognizers"
import { clientChosen } from "@/features/voice/hearing/client"
import { choiceWanted } from "@/features/voice/hearing/model"
import { useVoiceSettings } from "@/features/voice/settings/useVoiceSettings"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The model that writes down what people say to this KT. */
const emit = defineEmits(["settled"]) // it is known whether the row is there
const { t } = useI18n()
const { isCompact } = useDensity()
/** Voice shares its page settings. Models owns the shortcut from a message box. */
const props = defineProps({ source: Object })
const auth = useAuthStore()
const all = props.source || useVoiceSettings()
const settings = all.settings
const open = ref(false)
if (!props.source) watch(all.settled, () => emit("settled"))
// Whoever was led here from a message box wants to choose.
watch(
  () => !props.source && settings.value && choiceWanted.value,
  (wanted) => {
    if (!wanted) return
    choiceWanted.value = false
    open.value = true
  },
  { immediate: true },
)

const browsers = computed(() => browserRecognizers.list())
const browser = computed(() => browsers.value.find((one) => one.selector === clientChosen.value?.selector))
const missing = computed(() => clientChosen.value && !browser.value)
const selector = computed(() => settings.value.model || settings.value.usual)
const host = computed(() => settings.value.models.find((one) => one.selector === selector.value))
const shown = computed(() => browser.value?.label || clientChosen.value?.label || host.value?.name || selector.value || t("voiceModel.nothing"))
const locked = computed(() => !clientChosen.value && settings.value.model && !host.value?.available)
const hint = computed(() => (clientChosen.value ? t("voiceModel.browserHint") : t(auth.mayChangeHost || browsers.value.length ? "voiceModel.modelHint" : "voiceModel.modelOfHost")))
const status = computed(() => {
  if (missing.value) return t("voiceModel.browserMissing")
  if (locked.value) return t("voiceModel.locked")
  if (props.source && !clientChosen.value && host.value && host.value.kind !== "here") return t("voiceModel.cloudHint")
  return ""
})
</script>
