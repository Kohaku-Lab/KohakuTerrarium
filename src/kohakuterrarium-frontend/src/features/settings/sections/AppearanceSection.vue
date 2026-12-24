<template>
  <SectionShell :title="t('settings.section.appearance')" :hint="t('settings.desc.appearance')" bare>
    <div class="flex flex-col gap-6" data-test="settings-appearance">
      <SettingsGroup data-place="look" :title="t('settings.appearance.look')">
        <SettingsRow :title="t('common.theme')" inline>
          <el-switch :model-value="theme.dark" :active-text="t('common.dark')" :inactive-text="t('common.light')" @change="theme.toggle()" />
        </SettingsRow>
        <SettingsRow :title="t('common.language')" :hint="t('settings.languageHint')">
          <el-select :model-value="localeStore.locale" size="small" class="!w-40" @change="localeStore.setLocale">
            <el-option v-for="option in localeOptions" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
        </SettingsRow>
        <SettingsRow data-test="settings-layout" :title="t('density.layout')" :hint="t('density.layoutHint')">
          <el-segmented :model-value="layout" :options="layoutOptions" size="small" @change="setOverride" />
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup data-place="display" :title="t('settings.appearance.display')">
        <SettingsRow :title="isCompact ? t('settings.prefs.mobileZoom') : t('settings.prefs.desktopZoom')" :hint="t('settings.appearance.zoomHint')">
          <KButton size="sm" variant="ghost" icon="i-carbon-subtract" :aria-label="t('settings.appearance.zoomOut')" @click="setZoom(zoom - ZOOM_STEP)" />
          <input type="range" :value="zoom" :min="MIN_UI_ZOOM" :max="MAX_UI_ZOOM" :step="ZOOM_STEP" class="w-28 accent-iolite" :aria-label="t('settings.prefs.desktopZoom')" @input="setZoom(parseFloat($event.target.value))" />
          <KButton size="sm" variant="ghost" icon="i-carbon-add" :aria-label="t('settings.appearance.zoomIn')" @click="setZoom(zoom + ZOOM_STEP)" />
          <span class="w-10 text-right font-mono kt-text-caption text-warm-500">{{ Math.round(zoom * 100) }}%</span>
          <KButton v-if="isCompact" size="sm" variant="ghost" icon="i-carbon-reset" :aria-label="t('common.reset')" @click="setZoom(defaultZoom)" />
          <KButton v-else size="sm" variant="ghost" @click="setZoom(defaultZoom)">{{ t("common.reset") }}</KButton>
        </SettingsRow>
        <SettingsRow :title="t('settings.prefs.readingSize')" :hint="t('settings.prefs.readingSizeHint')">
          <el-segmented :model-value="theme.readingSize" :options="readingSizeOptions" size="small" @change="theme.setReadingSize" />
        </SettingsRow>
        <SettingsRow data-test="settings-graph-chat" :title="t('settings.appearance.graphChat')" :hint="t('settings.appearance.graphChatHint')">
          <KButton size="sm" variant="ghost" icon="i-carbon-subtract" :aria-label="t('graph.chat.smaller')" :disabled="!canStep(-1)" @click="stepSize(-1)" />
          <input type="range" :value="graphChat" :min="GRAPH_CHAT.min" :max="GRAPH_CHAT.max" :step="GRAPH_CHAT.step" class="w-28 accent-iolite" :aria-label="t('settings.appearance.graphChat')" @input="setGraphChat($event.target.value)" />
          <KButton size="sm" variant="ghost" icon="i-carbon-add" :aria-label="t('graph.chat.larger')" :disabled="!canStep(1)" @click="stepSize(1)" />
          <span class="w-10 text-right font-mono kt-text-caption text-warm-500">{{ Math.round(graphChat * 100) }}%</span>
          <KButton v-if="isCompact" size="sm" variant="ghost" icon="i-carbon-reset" :aria-label="t('common.reset')" @click="resetGraphChat" />
          <KButton v-else size="sm" variant="ghost" @click="resetGraphChat">{{ t("common.reset") }}</KButton>
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup data-place="open-file" :title="t('settings.workspace.title')">
        <SettingsRow data-test="settings-open-file" :title="t('settings.workspace.openFile')" :hint="t('settings.workspace.openFileHint')" inline>
          <el-switch :model-value="tellsOpenFile" @change="tellsOpenFile = $event" />
        </SettingsRow>
      </SettingsGroup>
    </div>
  </SectionShell>
</template>

<script setup>
import { computed } from "vue"

import { tellsOpenFile } from "@/features/session/model/files/reference/tellsOpenFile"
import SectionShell from "@/features/session/settings/SectionShell.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import KButton from "@/design/ActionButton.vue"
import { useDensity } from "@/platform/device/useDensity"
import { LOCALE_DISPLAY_NAMES, SUPPORTED_LOCALES, useLocaleStore } from "@/platform/i18n/locale"
import { GRAPH_CHAT, useGraphChatSize } from "@/platform/theme/graphChatSize"
import { DEFAULT_DESKTOP_ZOOM, DEFAULT_MOBILE_ZOOM, MAX_UI_ZOOM, MIN_UI_ZOOM, READING_SIZES, useThemeStore } from "@/platform/theme/theme"
import { useI18n } from "@/platform/i18n/i18n"

const ZOOM_STEP = 0.05

const theme = useThemeStore()
const localeStore = useLocaleStore()
const { t } = useI18n()
const { size: graphChat, setSize: setGraphChat, stepSize, canStep, resetSize: resetGraphChat } = useGraphChatSize()
const { isCompact, override, setOverride } = useDensity()

const localeOptions = SUPPORTED_LOCALES.map((value) => ({ value, label: LOCALE_DISPLAY_NAMES[value] || value }))
const LAYOUTS = ["auto", "compact", "desktop"]
const layoutOptions = computed(() => LAYOUTS.map((value) => ({ value, label: t(`density.${value}`) })))
const layout = computed(() => (LAYOUTS.includes(override.value) ? override.value : "desktop"))
const readingSizeOptions = computed(() => READING_SIZES.map((value) => ({ value, label: t(`settings.prefs.readingSize.${value}`) })))

// Zoom is kept per device class; the row shows the one this screen uses.
const zoom = computed(() => (isCompact.value ? theme.mobileZoom : theme.desktopZoom))
const defaultZoom = computed(() => (isCompact.value ? DEFAULT_MOBILE_ZOOM : DEFAULT_DESKTOP_ZOOM))

function setZoom(value) {
  if (isCompact.value) theme.setMobileZoom(value)
  else theme.setDesktopZoom(value)
}
</script>
