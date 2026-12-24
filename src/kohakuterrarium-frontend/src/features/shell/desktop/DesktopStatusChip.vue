<template>
  <button v-if="visible" class="relative flex items-center justify-center gap-1 shrink-0 hover:text-warm-700 dark:hover:text-warm-300 transition-colors" :class="iconOnly ? '' : 'status-seg'" :title="tooltip" :aria-label="keepingAwake ? t('desktop.chip.awake') : t('desktop.chip.label')" data-test="desktop-chip" @click="openDesktopSettings">
    <span :class="[keepingAwake ? 'i-carbon-cafe' : 'i-carbon-screen', iconOnly ? '' : 'kt-text-caption']" />
    <span v-if="!iconOnly">{{ t("desktop.chip.label") }}</span>
    <span v-if="!settings.firstRunDismissed" class="w-1.5 h-1.5 rounded-full bg-iolite-mark" :class="iconOnly ? 'absolute top-1 right-1' : ''" data-test="desktop-chip-dot" />
  </button>
</template>

<script setup>
import { computed } from "vue"

import { keepingAwake } from "@/features/shell/desktop/useKeepAwake"
import { useShellSettings } from "@/platform/desktop/useShellSettings"
import { displayAccelerator } from "@/platform/desktop/accelerator"
import { openDesktopSettings } from "@/features/shell/desktop/desktopSettings"
import { useI18n } from "@/platform/i18n/i18n"

/** The desktop app's settings at a glance, opening their section; nothing in a browser. `iconOnly` leaves the label to the tooltip. */
defineProps({ iconOnly: { type: Boolean, default: false } })

const { t } = useI18n()
const shell = useShellSettings()

const settings = computed(() => shell.settings.value || {})
const visible = computed(() => shell.settings.value !== null)

const tooltip = computed(() => {
  const state = (on) => t(on ? "desktop.chip.on" : "desktop.chip.off")
  const shortcut = settings.value.summonShortcut
  const lines = [t("desktop.chip.tooltip"), `${t("settings.desktop.trayTitle")}: ${state(settings.value.closeToTray)}`, `${t("settings.desktop.restoreTitle")}: ${state(settings.value.restorePopouts !== false)}`, `${t("settings.desktop.summonTitle")}: ${shortcut ? displayAccelerator(shortcut) : t("desktop.chip.notSet")}`]
  if (keepingAwake.value) lines.unshift(t("desktop.chip.awake"))
  return lines.join("\n")
})
</script>
