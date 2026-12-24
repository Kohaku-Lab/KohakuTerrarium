<template>
  <SectionShell :title="t('settings.desktop.sectionStartup')" :hint="t('settings.startup.desc')" bare>
    <SettingsGroup data-place="at-login">
      <SettingsRow :title="t('settings.desktop.autostartTitle')" :hint="hint" :status="state.gone ? t('cluster.login.gone') : ''" tone="warn" inline>
        <template v-if="state.to_outlive_logout" #detail>
          <div class="kt-text-caption mt-1 text-warm-500" data-test="outlive-logout">
            {{ t("settings.startup.logout") }} <code class="font-mono text-warm-700 dark:text-warm-200 [overflow-wrap:anywhere] select-all">{{ state.to_outlive_logout }}</code>
          </div>
        </template>
        <el-switch v-if="state.can_switch" :model-value="state.on" :loading="busy" :aria-label="t('settings.desktop.autostartTitle')" data-test="server-at-login" @change="change" />
        <span v-else class="kt-text-body text-warm-600 dark:text-warm-300" data-test="server-at-login-state">{{ t(state.on ? "settings.startup.on" : "settings.startup.off") }}</span>
      </SettingsRow>
    </SettingsGroup>
  </SectionShell>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessage } from "element-plus"
import { storeToRefs } from "pinia"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import SectionShell from "@/features/session/settings/SectionShell.vue"
import { useServerStartStore } from "@/features/settings/startup/serverStart"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Whether the KT server starts at login: a switch for whoever runs this KT, the state for the others. */
const { t } = useI18n()
const start = useServerStartStore()
const { state } = storeToRefs(start)
const busy = ref(false)
const hint = computed(() => {
  const { can_switch: canSwitch, computer } = state.value
  if (!canSwitch) return t("settings.startup.others")
  return computer ? t("settings.startup.hintThere", { computer }) : t("settings.startup.hint")
})

async function change(on) {
  busy.value = true
  try {
    await start.change(on)
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  } finally {
    busy.value = false
  }
}
useServerChanged(["settings"], () => busy.value || start.load())
</script>
