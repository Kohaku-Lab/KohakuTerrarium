<template>
  <SettingsGroup data-place="attention" :title="t('attention.title')" :description="t('attention.hint')" data-test="attention-settings">
    <AttentionRule v-if="rule" :rule="rule" :change="save" :touch="isCompact" rows />
  </SettingsGroup>
</template>

<script setup>
import { onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import AttentionRule from "@/features/room/attention/AttentionRule.vue"
import { settingsAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** When channel messages are read in the whole KT, where a channel does not say otherwise. */
const { t } = useI18n()
const { isCompact } = useDensity()
const rule = ref(null)

async function save(values) {
  try {
    rule.value = await settingsAPI.saveAttention(values)
    ElMessage.success(t("settings.spawn.saved"))
  } catch (error) {
    ElMessage.error(apiErrorDetail(error))
  }
}

async function load() {
  try {
    rule.value = await settingsAPI.getAttention()
  } catch {
    /* A server without the setting shows none. */
  }
}
onMounted(load)
useServerChanged(["settings"], load)
</script>
