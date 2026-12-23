<template>
  <div v-if="!available" class="flex items-center gap-3 flex-wrap" data-test="gem-device-notices">
    <span class="flex-1 min-w-48" :class="HINT">{{ mode === "none" ? t(`settings.prefs.notificationPermissionHint.${permission}`) : t("gems.tell.deviceOff") }}</span>
    <button v-if="mode !== 'none'" type="button" class="h-8 px-3 rounded-lg kt-text-body text-iolite hover:bg-iolite/10 disabled:opacity-50" :disabled="asking" data-test="gem-device-allow" @click="allow">{{ t("gems.tell.deviceOn") }}</button>
  </div>
</template>

<script setup>
import { useNotificationAccess } from "@/features/attention/store/useNotificationAccess"
import { HINT } from "@/features/gems/setup/words"
import { useAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { useI18n } from "@/platform/i18n/i18n"

/** Says when this device shows no notifications of the app, and turns them on. */
const { t } = useI18n()
const prefs = useAttentionPrefs()
const { permission, asking, available, mode, request } = useNotificationAccess()

const allow = () => (mode.value === "request" ? request() : prefs.set("systemNotifications", true))
</script>
