<template>
  <SettingsRow v-if="settings" :title="t('pictureModel.title')" :hint="t('pictureModel.hint')" :status="problem" tone="warn" data-place="picture-model">
    <PickerPill :open="open" :label="shown" :heard-as="`${t('pictureModel.title')}: ${shown}`" @open="open = true" />
    <el-drawer v-model="open" :title="t('pictureModel.title')" :direction="isCompact ? 'btt' : 'rtl'" :size="isCompact ? '85%' : 'min(460px, 90%)'" append-to-body data-test="picture-drawer">
      <PictureChoices :all="all" :model="settings.model" :follow="t('pictureModel.signedIn')" :follow-detail="nameOf(settings.usual) || t('pictureModel.nothing')" :last="settings.last_pictures" :references="references" :busy="all.busy.value" @choose="all.save" />
    </el-drawer>
  </SettingsRow>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElDrawer } from "element-plus"

import SettingsRow from "@/design/settings/SettingsRow.vue"
import PickerPill from "@/features/settings/models/use/PickerPill.vue"
import PictureChoices from "@/features/models/pictures/PictureChoices.vue"
import { usePictureSettings } from "@/features/models/pictures/usePictureSettings"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The model that draws for every creature that has the tool, unless its conversation names another. */
const emit = defineEmits(["settled"]) // it is known whether the row is there
const { t } = useI18n()
const { isCompact } = useDensity()
const all = usePictureSettings()
const settings = all.settings
watch(all.settled, () => emit("settled"))
const open = ref(false)

const found = (selector) => settings.value.models.find((one) => one.selector === selector)
const nameOf = (selector) => found(selector)?.name || selector
const shown = computed(() => nameOf(settings.value.model || settings.value.usual) || t("pictureModel.nothing"))
const references = computed(() => found(settings.value.model || settings.value.usual)?.references || 0)
const problem = computed(() => (settings.value.model && !found(settings.value.model)?.available ? t("pictureModel.locked") : ""))
</script>
