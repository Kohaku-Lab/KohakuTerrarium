<template>
  <SectionShell :title="t('settings.section.notifications')" :hint="t('settings.prefs.attentionHint')" bare>
    <div class="flex flex-col gap-6" data-test="settings-notifications">
      <SettingsGroup data-place="badges" data-attention-group="in-app" :title="t('settings.prefs.inAppIndicators')" :description="t('settings.prefs.inAppIndicatorsHint')">
        <template #action><el-switch :aria-label="t('settings.prefs.inAppIndicators')" data-in-app-toggle :model-value="inAppIndicatorsEnabled" @change="setInAppIndicators" /></template>
        <SettingsRow v-for="item in inAppAttentionSettings" :key="item.key" :data-attention-setting="item.key" :off="!inAppIndicatorsEnabled" :title="t(item.label)" :hint="t(item.hint)" inline>
          <el-switch :model-value="attentionPrefs.state[item.key]" :disabled="!inAppIndicatorsEnabled" @change="setAttentionPreference(item.key, $event)" />
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup data-place="notifications" data-attention-group="notifications" :data-desktop-surface="desktopSurface">
        <SettingsRow :title="t('settings.prefs.systemNotifications')" :hint="permissionHint" :status="t(`settings.prefs.notificationPermission.${notificationPermission}`)" :tone="permissionTone">
          <KButton v-if="permissionMode === 'request'" variant="primary" size="sm" data-notification-permission-action :disabled="requestingNotificationPermission" @click="grantNotificationPermission">{{ t("settings.prefs.allowNotifications") }}</KButton>
          <el-switch v-else-if="permissionMode === 'switch'" data-system-notifications :model-value="attentionPrefs.state.systemNotifications" @change="setAttentionPreference('systemNotifications', $event)" />
        </SettingsRow>
        <SettingsRow v-for="item in notificationAttentionSettings" :key="item.key" :data-attention-setting="item.key" :disabled="!notificationsAvailable || undefined" :off="!notificationsAvailable" :title="t(item.label)" :hint="t(item.hint)" inline>
          <el-switch :model-value="attentionPrefs.state[item.key]" :disabled="!notificationsAvailable" @change="setAttentionPreference(item.key, $event)" />
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup data-place="sound" data-attention-group="sound" :title="t('settings.prefs.attentionSound')" :description="t('settings.prefs.attentionSoundHint')">
        <template #action><el-switch :aria-label="t('settings.prefs.attentionSound')" data-attention-setting="attentionSound" :model-value="attentionPrefs.state.attentionSound" @change="setAttentionPreference('attentionSound', $event)" /></template>
        <SettingsRow v-for="item in soundAttentionSettings" :key="item.key" :data-attention-setting="item.key" :off="!attentionPrefs.state.attentionSound" :title="t(item.label)" :hint="t(item.hint)" inline>
          <el-switch :model-value="attentionPrefs.state[item.key]" :disabled="!attentionPrefs.state.attentionSound" @change="setAttentionPreference(item.key, $event)" />
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup data-place="window-attention" data-attention-group="desktop" :title="t('settings.prefs.desktopAttention')">
        <SettingsRow data-attention-setting="desktopAttention" :title="t('settings.prefs.desktopAttention')" :hint="t('settings.prefs.desktopAttentionHint')" inline>
          <span class="kt-text-micro px-1.5 rounded bg-warm-200/60 dark:bg-warm-800 text-warm-500">{{ t("settings.prefs.desktopOnly") }}</span>
          <el-switch :aria-label="t('settings.prefs.desktopOnly')" :model-value="attentionPrefs.state.desktopAttention" @change="setAttentionPreference('desktopAttention', $event)" />
        </SettingsRow>
      </SettingsGroup>
    </div>
  </SectionShell>
</template>

<script setup>
import { computed } from "vue"

import SectionShell from "@/features/session/settings/SectionShell.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import KButton from "@/design/ActionButton.vue"
import { requestAttentionAudioUnlock } from "@/features/attention/store/useAttentionEffects"
import { useNotificationAccess } from "@/features/attention/store/useNotificationAccess"
import { useAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const attentionPrefs = useAttentionPrefs()

const { desktop: desktopSurface, hostShows: hostNotifications, permission: notificationPermission, asking: requestingNotificationPermission, available: notificationsAvailable, mode: permissionMode, request: grantNotificationPermission } = useNotificationAccess()

const inAppAttentionSettings = [
  { key: "dynamicTitle", label: "settings.prefs.dynamicTitle", hint: "settings.prefs.dynamicTitleHint" },
  { key: "completionBadge", label: "settings.prefs.completionBadge", hint: "settings.prefs.completionBadgeHint" },
  { key: "inputRequiredBadge", label: "settings.prefs.inputRequiredBadge", hint: "settings.prefs.inputRequiredBadgeHint" },
  { key: "faviconBadge", label: "settings.prefs.faviconBadge", hint: "settings.prefs.faviconBadgeHint" },
]
const notificationAttentionSettings = [
  { key: "notifyWaiting", label: "settings.prefs.notifyWaiting", hint: "settings.prefs.notifyWaitingHint" },
  { key: "notifyCompletion", label: "settings.prefs.notifyCompletion", hint: "settings.prefs.notifyCompletionHint" },
  { key: "notificationPreview", label: "settings.prefs.notificationPreview", hint: "settings.prefs.notificationPreviewHint" },
]
const soundAttentionSettings = [
  { key: "soundWaiting", label: "settings.prefs.soundWaiting", hint: "settings.prefs.soundWaitingHint" },
  { key: "soundCompletion", label: "settings.prefs.soundCompletion", hint: "settings.prefs.soundCompletionHint" },
]

const inAppIndicatorsEnabled = computed(() => inAppAttentionSettings.some((item) => attentionPrefs.state[item.key]))
const permissionHint = computed(() => {
  if (desktopSurface.value && !hostNotifications.value) return t("settings.prefs.notificationPermissionHint.desktop")
  if (!desktopSurface.value && notificationPermission.value !== "granted") return t(`settings.prefs.notificationPermissionHint.${notificationPermission.value}`)
  return t("settings.prefs.notificationEnabledHint")
})

const permissionTone = computed(() => ({ granted: "ok", default: "warn", denied: "error", unsupported: "error", homescreen: "warn" })[notificationPermission.value] || "muted")

function setAttentionPreference(key, value) {
  attentionPrefs.set(key, value)
  if (key === "attentionSound" && value) requestAttentionAudioUnlock()
}

function setInAppIndicators(value) {
  for (const item of inAppAttentionSettings) attentionPrefs.set(item.key, value)
}

defineExpose({ attentionPrefs, desktopSurface, notificationPermission, setAttentionPreference })
</script>
