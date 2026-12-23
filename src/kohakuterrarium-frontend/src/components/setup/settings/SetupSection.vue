<template>
  <div class="flex flex-col gap-6" data-test="setup-section">
    <p v-if="!view" class="m-0 text-sm" :class="setup.failed ? 'text-coral' : 'text-warm-500'">{{ t(setup.failed ? "setup.unreachable" : "common.loading") }}</p>
    <template v-else-if="view.audience === 'guest' || connecting">
      <button v-if="view.audience !== 'guest'" type="button" class="kt-tap-around self-start flex items-center gap-1 bg-transparent border-none text-sm text-iolite" data-test="setup-section-back" @click="connecting = false"><span class="i-carbon-chevron-left" />{{ t("setup.section") }}</button>
      <SetupScreen again class="!mx-0" />
    </template>
    <template v-else>
      <SettingsGroup :title="t('setup.model')">
        <SettingsRow :title="view.connected ? t('setup.connected') : t('setup.notConnected')" :hint="view.connected ? view.model || creatureName : ''">
          <KButton data-test="setup-again" @click="connecting = true">{{ t(view.connected ? "setup.again" : "setup.connect") }}</KButton>
        </SettingsRow>
        <SettingsRow v-for="login in view.logins" :key="login.source" :title="login.title.text" :hint="login.source === 'codex-cli' ? `${login.path} · ${t('setup.loginKept')}` : login.path">
          <KButton :data-test="`setup-withdraw-${login.source}`" :disabled="busy" @click="run(() => setupAPI.withdraw(login.source))">{{ t("setup.withdraw") }}</KButton>
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup :title="view.approvals.title.text" :description="view.approvals.detail.text">
        <SettingsRow v-for="option in view.approvals.options" :key="option.id" :title="option.title.text" :hint="option.detail.text" inline>
          <span v-if="view.approvals.chosen === option.id" class="flex items-center gap-1.5 text-sm text-iolite" :data-test="`setup-asks-${option.id}`"><span class="i-carbon-checkmark-filled" />{{ t("setup.now") }}</span>
          <KButton v-else :data-test="`setup-choose-${option.id}`" :disabled="busy" @click="run(() => setupAPI.approvals(option.id))">{{ t("setup.choose") }}</KButton>
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup v-if="!cluster.isCluster" :title="t('setup.learn')">
        <SettingsRow :title="view.texts.tutorial_title.text" :hint="view.texts.tutorial.text">
          <KButton data-test="setup-tutorial" :disabled="busy" @click="run(() => openTutorial())">{{ t("setup.startTutorial") }}</KButton>
        </SettingsRow>
        <SettingsRow v-if="view.connected" :title="view.texts.demo_title.text" :hint="view.texts.demo.text">
          <KButton data-test="setup-start-demo" :disabled="busy" @click="run(() => openTutorial({ demo: true }))">{{ t("setup.startDemo") }}</KButton>
        </SettingsRow>
        <SettingsRow v-if="view.practice" :title="t('setup.practice')" :hint="view.practice">
          <KButton data-test="setup-remove-practice" :disabled="busy" @click="removePractice">{{ t("setup.removePractice") }}</KButton>
        </SettingsRow>
      </SettingsGroup>
      <p v-if="error" class="m-0 text-sm text-coral" role="alert" data-test="setup-section-error">{{ error }}</p>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from "vue"
import { ElMessageBox } from "element-plus"

import KButton from "@/components/common/ActionButton.vue"
import SetupScreen from "@/components/setup/screen/SetupScreen.vue"
import { errorOf, openTutorial } from "@/components/setup/sessions"
import { connecting, loadSetup, setup } from "@/components/setup/state"
import SettingsGroup from "@/components/settings/ui/SettingsGroup.vue"
import SettingsRow from "@/components/settings/ui/SettingsRow.vue"
import { useClusterStore } from "@/stores/cluster"
import { useI18n } from "@/utils/i18n"
import { setupAPI } from "@/utils/setupApi"

/**
 * Setup after the first run: another model, the logins of other applications
 * KT reads, whether creatures ask, and the tutorial with its practice folder.
 */
const { t } = useI18n()
const cluster = useClusterStore()
const busy = ref(false)
const error = ref("")
const view = computed(() => setup.view)
const creatureName = computed(() => view.value.defaults.creature_text.text)

onBeforeUnmount(() => (connecting.value = false))

async function run(work) {
  if (busy.value) return
  busy.value = true
  error.value = ""
  try {
    await work()
    await loadSetup()
  } catch (err) {
    error.value = errorOf(err)
  } finally {
    busy.value = false
  }
}

async function removePractice() {
  try {
    await ElMessageBox.confirm(t("setup.removePracticeBody", { path: view.value.practice }), t("setup.removePractice"), {
      type: "warning",
      confirmButtonText: t("common.delete"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return
  }
  await run(() => setupAPI.tutorialStep("remove"))
}

loadSetup()
</script>
