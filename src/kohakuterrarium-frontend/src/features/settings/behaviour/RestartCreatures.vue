<template>
  <SettingsGroup v-if="node.isSeparate" data-place="restart-creatures">
    <SettingsRow :title="t('settings.node.restart')" :hint="t('settings.node.restartHint')" :status="leftOut && t('node.leftOut', { names: leftOut })" tone="warn">
      <KButton size="sm" :disabled="node.asking" data-test="node-restart" @click="restart">{{ t("behaviour.restart") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useNodeProcessStore } from "@/features/cluster/store/nodeProcess"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** Restarts all creatures; there while they run in a process of their own. */
const { t } = useI18n()
const node = useNodeProcessStore()
const leftOut = computed(() => (node.status.left_out || []).join(", "))

async function restart() {
  try {
    await node.restart()
    ElMessage.success(t("settings.node.restarted"))
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}
</script>
