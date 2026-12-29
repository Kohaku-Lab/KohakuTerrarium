<template>
  <div v-if="visible" class="fixed bottom-8 right-4 z-40 w-80 max-w-[calc(100vw-2rem)] rounded-lg border border-solid border-warm-200 dark:border-warm-700 bg-warm-50 dark:bg-warm-900 shadow-lg p-4 flex flex-col gap-3 kt-text-caption" :aria-label="t('desktop.firstRun.title')" role="dialog" data-test="desktop-first-run">
    <div class="flex items-center gap-2 kt-text-body font-medium text-warm-800 dark:text-warm-200">
      <span class="i-carbon-screen text-iolite" />
      {{ t("desktop.firstRun.title") }}
    </div>
    <div class="text-warm-500">{{ t("desktop.firstRun.intro") }}</div>

    <div class="flex items-start justify-between gap-3" data-first-run="tray">
      <div>
        <div class="font-medium text-warm-700 dark:text-warm-300">{{ t("settings.desktop.trayTitle") }}</div>
        <div class="kt-text-caption text-warm-400 mt-0.5">{{ t("settings.desktop.trayHint") }}</div>
      </div>
      <el-switch :aria-label="t('settings.desktop.trayTitle')" :model-value="settings.closeToTray === true" @change="(value) => shell.patch({ closeToTray: value })" />
    </div>

    <div v-if="terminal.showTerminal.value" class="flex items-start justify-between gap-3" data-first-run="terminal">
      <div>
        <div class="font-medium text-warm-700 dark:text-warm-300">{{ t("settings.desktop.terminalTitle") }}</div>
        <div class="kt-text-caption text-warm-400 mt-0.5">{{ t("settings.desktop.terminalHint") }}</div>
        <div v-if="terminal.error.value" class="mt-0.5 kt-text-caption text-coral" data-first-run-terminal-error>{{ terminal.error.value }}</div>
        <div v-else-if="terminal.justChanged.value && terminal.terminalEnabled.value" class="mt-0.5 kt-text-caption text-iolite dark:text-iolite-light" data-first-run-terminal-reopen>{{ t("settings.desktop.terminalReopen") }}</div>
      </div>
      <el-switch :aria-label="t('settings.desktop.terminalTitle')" :model-value="terminal.terminalEnabled.value" :loading="terminal.busy.value" @change="terminal.setTerminal" />
    </div>

    <div v-if="autostart !== null" class="flex items-start justify-between gap-3" data-first-run="autostart">
      <div>
        <div class="font-medium text-warm-700 dark:text-warm-300">{{ t("settings.desktop.autostartTitle") }}</div>
        <div class="kt-text-caption text-warm-400 mt-0.5">{{ t("settings.desktop.autostartHint") }}</div>
      </div>
      <el-switch :aria-label="t('settings.desktop.autostartTitle')" :model-value="autostart" @change="setLogin" />
    </div>

    <div class="flex justify-between gap-2">
      <el-button size="small" data-first-run="open-settings" @click="openSettings">{{ t("desktop.firstRun.openSettings") }}</el-button>
      <el-button size="small" type="primary" data-first-run="done" @click="dismiss">{{ t("desktop.firstRun.done") }}</el-button>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import { loadSetup, setup, unfinished } from "@/state/setup/state"
import { useShellSettings } from "@/platform/desktop/useShellSettings"
import { useTerminalCommand } from "@/platform/desktop/useTerminalCommand"
import { openDesktopSettings } from "@/features/shell/desktop/desktopSettings"
import { useTabsStore } from "@/state/tabs/tabs"
import { desktopCapabilities, getAutostart, setAutostart } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const shell = useShellSettings()
const autostart = ref(null)
const sourceDevelopment = ref(false)
const terminal = useTerminalCommand({ sourceDevelopment })

const settings = computed(() => shell.settings.value || {})
// The app's own switches wait until a first session has answered.
const settingUp = computed(() => !setup.failed && (!setup.view || unfinished(setup.view)))
// It would lie over the switches and buttons of the settings, which hold the same choices.
const inSettings = computed(() => useTabsStore().shownTabs.some((tab) => tab.kind === "settings"))
const visible = computed(() => shell.settings.value !== null && settings.value.firstRunDismissed !== true && !settingUp.value && !inSettings.value)
watch(
  () => shell.settings.value !== null && settings.value.firstRunDismissed !== true && !setup.view,
  (unknown) => unknown && loadSetup(),
  { immediate: true },
)

async function setLogin(enabled) {
  const applied = await setAutostart(enabled)
  if (applied !== null) autostart.value = applied
}

function dismiss() {
  void shell.patch({ firstRunDismissed: true })
}

function openSettings() {
  dismiss()
  openDesktopSettings()
}

onMounted(async () => {
  autostart.value = await getAutostart()
  const capabilities = await desktopCapabilities()
  sourceDevelopment.value = capabilities?.sourceDevelopment === true
  if (sourceDevelopment.value === false) await terminal.loadShims()
})
</script>
