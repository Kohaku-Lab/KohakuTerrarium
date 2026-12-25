<template>
  <SettingsGroup data-place="first-model" data-test="providers-show">
    <SettingsRow :title="view?.connected ? t('setup.connected') : view ? t('setup.notConnected') : t('setup.connect')" :hint="view?.connected ? nameOfModel(view.model) || view.defaults.creature_text.text : t('connect.providers')" :status="error" tone="error">
      <KButton size="sm" :variant="view && !view.connected ? 'primary' : undefined" data-test="setup-again" @click="connectModel({ show: true })">{{ t(view?.connected ? "connect.another" : "setup.connect") }}</KButton>
    </SettingsRow>
    <SettingsRow v-for="login in view?.logins || []" :key="login.source" :title="login.title.text" :hint="login.source === 'codex-cli' ? `${login.path} · ${t('setup.loginKept')}` : login.path">
      <KButton size="sm" :data-test="`setup-withdraw-${login.source}`" :disabled="busy" @click="withdraw(login.source)">{{ t("setup.withdraw") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { errorOf } from "@/features/setup/sessions"
import { setupAPI } from "@/features/setup/setupApi"
import { connectModel, loadSetup, setup } from "@/features/setup/state"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Whether a model answers, the way to connect one, and the logins of other applications KT reads. */
const { t } = useI18n()
const nameOfModel = useModelNames()
const busy = ref(false)
const error = ref("")
const view = computed(() => (setup.view?.audience === "owner" ? setup.view : null))

async function withdraw(source) {
  busy.value = true
  error.value = ""
  try {
    await setupAPI.withdraw(source)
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
