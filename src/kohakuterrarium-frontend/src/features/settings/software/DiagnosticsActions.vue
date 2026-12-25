<template>
  <div>
    <SettingsGroup data-place="details">
      <SettingsRow :title="t('software.help')" :hint="t('software.help.hint')" :status="error" tone="error">
        <KButton v-if="access.isOpen('logs') && auth.mayChangeHost" size="sm" icon="i-carbon-document" data-test="view-logs" @click="logsOpen = true">{{ t("about.viewLogs") }}</KButton>
        <KButton size="sm" icon="i-carbon-copy" :disabled="!data" data-test="copy-diagnostics" @click="copyDiagnostics">{{ t("about.copy") }}</KButton>
      </SettingsRow>
    </SettingsGroup>
    <ServerLogsModal v-model="logsOpen" />
  </div>
</template>

<script setup>
import { ref } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import ServerLogsModal from "@/features/settings/diagnostics/ServerLogsModal.vue"
import { copyText } from "@/platform/clipboard/clipboard"
import { useAccessStore } from "@/platform/hosts/access"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** What somebody needs who reports a problem: the log, and what this installation is. */
const props = defineProps({
  data: { type: Object, default: null },
  error: { type: String, default: "" },
})

const { t } = useI18n()
const access = useAccessStore()
const auth = useAuthStore()
const logsOpen = ref(false)

async function copyDiagnostics() {
  try {
    await copyText(JSON.stringify(props.data, null, 2))
    ElMessage.success(t("about.copied"))
  } catch {
    ElMessage.warning(t("about.copyFailed"))
  }
}
</script>
