<template>
  <SettingsGroup v-if="approvals" data-place="approvals">
    <SettingsRow :title="t('behaviour.ask')" :hint="t('behaviour.ask.hint')" :status="error" tone="error" inline>
      <el-switch :model-value="approvals.chosen === 'ask'" :disabled="busy" :aria-label="t('behaviour.ask')" data-test="setup-asks" @change="save" />
    </SettingsRow>
    <GateOptions v-if="approvals.chosen === 'ask'" />
  </SettingsGroup>
</template>

<script setup>
import { computed, ref } from "vue"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import GateOptions from "@/features/setup/settings/GateOptions.vue"
import { errorOf } from "@/features/setup/sessions"
import { setupAPI } from "@/features/setup/setupApi"
import { loadSetup, setup } from "@/features/setup/state"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Whether creatures ask before they run a command or change a file, for the whole KT. */
const { t } = useI18n()
const busy = ref(false)
const error = ref("")
const approvals = computed(() => setup.view?.approvals)

async function save(ask) {
  busy.value = true
  error.value = ""
  try {
    await setupAPI.approvals(ask ? "ask" : "free")
    await loadSetup()
  } catch (err) {
    error.value = errorOf(err)
  } finally {
    busy.value = false
  }
}

loadSetup()
useServerChanged(["settings"], loadSetup)
</script>
