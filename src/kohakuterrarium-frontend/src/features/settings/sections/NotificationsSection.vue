<template>
  <SectionShell :title="t('settings.section.notifications')" :hint="`${t('settings.desc.notifications')} ${t('settings.thisDevice')}`" bare>
    <div class="flex flex-col gap-6" data-test="settings-notifications">
      <SettingsGroup data-place="notifications" data-attention-group="notifications" :data-desktop-surface="desktopSurface">
        <SettingsRow v-if="!appTells" :title="t('settings.prefs.systemNotifications')" :hint="permissionHint" :status="permissionStatus" :tone="permissionTone" :inline="permissionMode === 'switch'">
          <KButton v-if="permissionMode === 'request'" variant="primary" size="sm" data-notification-permission-action :disabled="requestingNotificationPermission" @click="grantNotificationPermission">{{ t("settings.prefs.allowNotifications") }}</KButton>
          <el-switch v-else-if="permissionMode === 'switch'" data-system-notifications :model-value="attentionPrefs.state.systemNotifications" @change="setAttentionPreference('systemNotifications', $event)" />
        </SettingsRow>
        <template v-if="notificationsAvailable && !appTells">
          <SettingsRow v-for="item in notificationAttentionSettings" :key="item.key" class="!pl-8" :data-attention-setting="item.key" :title="t(item.label)" inline>
            <el-switch :model-value="attentionPrefs.state[item.key]" @change="setAttentionPreference(item.key, $event)" />
          </SettingsRow>
        </template>
        <PushRows :allow="grantNotificationPermission" />
        <SettingsRow v-if="desktopSurface" data-place="window-attention" data-attention-setting="desktopAttention" :title="t('settings.prefs.desktopAttention')" :hint="t('settings.prefs.desktopAttentionHint')" inline>
          <el-switch :model-value="attentionPrefs.state.desktopAttention" @change="setAttentionPreference('desktopAttention', $event)" />
        </SettingsRow>
      </SettingsGroup>

      <SettingsGroup data-place="sound" data-attention-group="sound">
        <SettingsRow data-attention-setting="attentionSound" :title="t('settings.prefs.attentionSound')" inline>
          <el-switch :model-value="attentionPrefs.state.attentionSound" @change="setAttentionPreference('attentionSound', $event)" />
        </SettingsRow>
        <template v-if="attentionPrefs.state.attentionSound">
          <SettingsRow v-for="item in soundAttentionSettings" :key="item.key" class="!pl-8" :data-attention-setting="item.key" :title="t(item.label)" inline>
            <el-switch :model-value="attentionPrefs.state[item.key]" @change="setAttentionPreference(item.key, $event)" />
          </SettingsRow>
        </template>
      </SettingsGroup>

      <SettingsGroup data-place="badges" data-attention-group="in-app">
        <SettingsRow :title="t('settings.prefs.inAppIndicators')" :hint="t('settings.prefs.inAppIndicatorsHint')" inline>
          <el-switch data-in-app-toggle :model-value="inAppIndicatorsEnabled" @change="setInAppIndicators" />
        </SettingsRow>
      </SettingsGroup>
      <SettingsFold v-if="inAppIndicatorsEnabled" :inside="[t('notifications.which')]" :places="['badge-kinds']">
        <SettingsGroup data-place="badge-kinds" :title="t('notifications.which')">
          <SettingsRow v-for="item in inAppAttentionSettings" :key="item.key" :data-attention-setting="item.key" :title="t(item.label)" inline>
            <el-switch :model-value="attentionPrefs.state[item.key]" @change="setAttentionPreference(item.key, $event)" />
          </SettingsRow>
        </SettingsGroup>
      </SettingsFold>
    </div>
  </SectionShell>
</template>

<script setup>
import { computed } from "vue"

import SectionShell from "@/design/settings/SectionShell.vue"
import PushRows from "@/features/settings/sections/PushRows.vue"
import SettingsFold from "@/features/settings/layout/SettingsFold.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import KButton from "@/design/ActionButton.vue"
import { push, switchPushOff } from "@/features/attention/push/push"
import { requestAttentionAudioUnlock } from "@/features/attention/store/useAttentionEffects"
import { useNotificationAccess } from "@/features/attention/store/useNotificationAccess"
import { useAttentionPrefs } from "@/state/attention/attentionPrefs"
import { appHands } from "@/platform/device/phoneApp"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const attentionPrefs = useAttentionPrefs()

const { desktop: desktopSurface, permission: notificationPermission, asking: requestingNotificationPermission, available: notificationsAvailable, mode: permissionMode, request: grantNotificationPermission } = useNotificationAccess()

/** The app of a phone has one switch for all of them. */
const appTells = appHands()

const inAppAttentionSettings = [
  { key: "dynamicTitle", label: "settings.prefs.dynamicTitle" },
  { key: "completionBadge", label: "settings.prefs.completionBadge" },
  { key: "inputRequiredBadge", label: "settings.prefs.inputRequiredBadge" },
  { key: "faviconBadge", label: "settings.prefs.faviconBadge" },
]
const notificationAttentionSettings = [
  { key: "notifyWaiting", label: "settings.prefs.notifyWaiting" },
  { key: "notifyCompletion", label: "settings.prefs.notifyCompletion" },
  { key: "notificationPreview", label: "settings.prefs.notificationPreview" },
]
const soundAttentionSettings = [
  { key: "soundWaiting", label: "settings.prefs.soundWaiting" },
  { key: "soundCompletion", label: "settings.prefs.soundCompletion" },
]

const inAppIndicatorsEnabled = computed(() => inAppAttentionSettings.some((item) => attentionPrefs.state[item.key]))
const permissionHint = computed(() => {
  if (permissionMode.value === "switch") return ""
  return t(`settings.prefs.notificationPermissionHint.${desktopSurface.value ? "desktop" : notificationPermission.value}`)
})
/** What stands in the way; where nothing does, the switch says it all. */
const permissionStatus = computed(() => (permissionMode.value === "none" && !desktopSurface.value ? t(`settings.prefs.notificationPermission.${notificationPermission.value}`) : ""))

const permissionTone = computed(() => ({ denied: "error", unsupported: "error", homescreen: "warn", app: "warn" })[notificationPermission.value] || "muted")

function setAttentionPreference(key, value) {
  attentionPrefs.set(key, value)
  if (key === "attentionSound" && value) requestAttentionAudioUnlock()
  if (key === "systemNotifications" && !value && push.on) switchPushOff()
}

function setInAppIndicators(value) {
  for (const item of inAppAttentionSettings) attentionPrefs.set(item.key, value)
}

defineExpose({ attentionPrefs, desktopSurface, notificationPermission, setAttentionPreference })
</script>
