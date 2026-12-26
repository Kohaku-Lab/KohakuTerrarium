<template>
  <div class="kt-v2-card divide-y divide-[var(--v2-line)]" data-test="models-in-use">
    <SettingsRow :title="t('settings.models.defaultTitle')" :hint="t('settings.models.defaultHint')" :status="problem" tone="warn" data-place="default-model">
      <KButton v-if="!inUse.standard.value && !usable" size="sm" variant="primary" data-connect-model @click="connectModel()">{{ t("setup.connect") }}</KButton>
      <ModelPick v-else :value="inUse.standard.value" :save="inUse.saveStandard" :none="t('settings.models.choose')" context />
    </SettingsRow>
    <SettingsRow v-if="usable || inUse.compaction.value" :title="t('compactModel.title')" :hint="t('compactModel.hint')" data-place="compaction-model">
      <div class="flex flex-col items-end tight:items-start gap-1">
        <ModelPick :value="inUse.compaction.value" :save="inUse.saveCompaction" :none="t('compactModel.own')" />
        <KButton v-if="inUse.compaction.value" size="sm" variant="ghost" class="tight:-ml-2 tight:[@media(pointer:coarse)]:!-ml-4" data-compaction-own @click="ownModel">{{ t("settings.models.ownModel") }}</KButton>
      </div>
    </SettingsRow>
    <PictureModel @settled="pictures = true" />
    <VoiceModel @settled="voice = true" />
    <CompactWhenIdle v-if="usable" @settled="idle = true" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import ModelPick from "@/features/models/choice/ModelPick.vue"
import CompactWhenIdle from "@/features/settings/models/use/CompactWhenIdle.vue"
import PictureModel from "@/features/settings/models/use/PictureModel.vue"
import VoiceModel from "@/features/settings/models/use/VoiceModel.vue"
import { presetKey } from "@/features/settings/models/presetModel"
import { connectModel } from "@/state/setup/state"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** Which model new creatures start with and which one writes the summaries, each with its picker. `settled` tells that no further row comes. */
const props = defineProps({
  inUse: { type: Object, required: true }, // of `useModelsInUse`
  models: { type: Array, default: () => [] },
})
const emit = defineEmits(["settled"])

const { t } = useI18n()
const usable = computed(() => props.models.some((model) => model.available !== false))
const pictures = ref(false)
const voice = ref(false)
const idle = ref(false)
watch(
  () => pictures.value && voice.value && (idle.value || !usable.value),
  (all) => all && emit("settled"),
)
/** Why the default model does not work now. */
const problem = computed(() => {
  const key = props.inUse.keys.value.default
  if (!key) return ""
  const model = props.models.find((one) => presetKey(one) === key)
  if (!model) return t("settings.models.defaultGone")
  if (model.provider_missing) return t("deleteProvider.gone", { name: model.provider })
  if (model.available === false) return t("settings.models.defaultLocked")
  return props.inUse.unknownOption.value ? t("settings.models.defaultOption") : ""
})

async function ownModel() {
  try {
    await props.inUse.saveCompaction("")
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}
</script>
