<template>
  <template v-if="why !== 'desktop'">
    <SettingsRow v-if="why !== 'app'" data-push-row :title="t(app ? 'settings.prefs.systemNotifications' : 'settings.push.title')" :hint="hint" :status="status" :tone="tone" :inline="!why && !push.failed">
      <KButton v-if="app && why === 'denied'" size="sm" data-push-allow @click="allowAgain">{{ t("settings.push.openPhone") }}</KButton>
      <KButton v-else-if="leadsToRemote" size="sm" data-push-remote @click="openSettingsSection('remote')">{{ t("settings.push.openRemote") }}</KButton>
      <el-switch v-else-if="!why" data-push-switch :model-value="push.on" :loading="push.busy" @change="turn" />
    </SettingsRow>
    <template v-if="push.on && !why">
      <template v-if="app">
        <SettingsRow class="!pl-8" data-push-waiting :title="t('settings.prefs.notifyWaiting')" :hint="t('settings.push.answerHint')" inline>
          <el-switch :model-value="prefs.state.notifyWaiting" @change="prefs.set('notifyWaiting', $event)" />
        </SettingsRow>
        <SettingsRow class="!pl-8" data-push-preview :title="t('settings.prefs.notificationPreview')" :hint="t('settings.push.previewHint')" inline>
          <el-switch :model-value="prefs.state.notificationPreview" @change="prefs.set('notificationPreview', $event)" />
        </SettingsRow>
        <SettingsRow class="!pl-8" data-push-works :title="t('settings.push.works')" :hint="t('settings.push.worksHint')" inline>
          <el-switch :model-value="push.works" :disabled="push.busy" @change="choose('works', $event)" />
        </SettingsRow>
      </template>
      <SettingsRow class="!pl-8" data-push-ended :title="t('settings.push.ended')" :hint="t('settings.push.endedHint')" inline>
        <el-switch :model-value="push.ended" :disabled="push.busy" @change="choose('ended', $event)" />
      </SettingsRow>
      <SettingsRow class="!pl-8" data-push-told :title="t('settings.push.told')" :hint="t('settings.push.toldHint')" inline>
        <el-switch :model-value="push.told" :disabled="push.busy" @change="choose('told', $event)" />
      </SettingsRow>
      <SettingsRow v-if="copies.possible" class="!pl-8" data-push-given :title="t('settings.push.given')" :hint="t('settings.push.givenHint')" inline>
        <el-switch :model-value="push.given" :disabled="push.busy" @change="choose('given', $event)" />
      </SettingsRow>
      <SettingsRow class="!pl-8" :title="t('settings.push.try')" :hint="t('settings.push.tryHint')" :status="tried" :tone="trouble ? 'error' : 'ok'">
        <KButton size="sm" data-push-try :disabled="push.busy || trying" @click="tryIt">{{ t("settings.push.tryNow") }}</KButton>
      </SettingsRow>
    </template>
    <SettingsRow v-for="device in others" :key="device.id" class="!pl-8" data-push-device :title="device.name || t('settings.push.device')" :hint="t('settings.push.other')" :status="device.trouble && t('settings.push.trouble', { why: device.trouble })" tone="warn">
      <KButton size="sm" :disabled="push.busy" @click="removeDevice(device.id)">{{ t("settings.push.remove") }}</KButton>
    </SettingsRow>
  </template>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useGivenStore } from "@/features/canvas/giving/given"
import { choose, push, readPush, removeDevice, switchPushOff, switchPushOn, thisDevice, tryPush, whyNoPush } from "@/features/attention/push/push"
import { keepRenewed } from "@/features/attention/push/renew"
import { useAttentionPrefs } from "@/state/attention/attentionPrefs"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { appHands } from "@/platform/device/phoneApp"
import { useI18n } from "@/platform/i18n/i18n"

/** Notifications for this browser while KT is closed, and the other devices that get them. */
const props = defineProps({
  /** Asks the user for the permission of the browser. */
  allow: { type: Function, required: true },
})

const { t } = useI18n()
const copies = useGivenStore()
const why = ref(whyNoPush())
const trying = ref(false)
const trouble = ref("")
const didTry = ref(false)

const others = computed(() => push.devices.filter((one) => one.id !== thisDevice()?.id))
const leadsToRemote = computed(() => why.value === "insecure")
// An address of Cloudflare that is another one after each opening.
const isPassing = window.location.hostname.endsWith(".trycloudflare.com")

const app = appHands()
const prefs = useAttentionPrefs()

const hint = computed(() => {
  if (app) return t(why.value === "denied" ? "settings.push.appDenied" : "settings.push.appHint")
  if (why.value) return t(`settings.push.why.${why.value}`)
  return t(isPassing ? "settings.push.passing" : "settings.push.hint")
})
const failed = computed(() => {
  if (push.failed) return push.failed === "service" ? t("settings.push.noService") : push.failed
  const last = push.on && thisDevice()?.trouble
  return last ? t("settings.push.trouble", { why: last }) : ""
})
const status = computed(() => (why.value ? t(`settings.push.short.${why.value}`) : failed.value))
const tone = computed(() => (why.value && why.value !== "denied" ? "warn" : "error"))
const tried = computed(() => {
  if (!didTry.value) return ""
  return trouble.value ? t("settings.push.trouble", { why: trouble.value }) : t("settings.push.sent")
})

async function turn(on) {
  if (on) {
    await switchPushOn(props.allow)
    if (push.on) keepRenewed()
  } else await switchPushOff()
  didTry.value = false
  why.value = whyNoPush()
}

/** Android asks only once; from then on its own settings have the switch, and it opens them. */
async function allowAgain() {
  await props.allow()
  why.value = whyNoPush()
}

/** The user comes back from those settings. */
const lookAgain = () => (why.value = whyNoPush())
onMounted(() => app && window.addEventListener("focus", lookAgain))
onBeforeUnmount(() => window.removeEventListener("focus", lookAgain))

async function tryIt() {
  trying.value = true
  try {
    trouble.value = await tryPush()
  } catch (error) {
    trouble.value = apiErrorDetail(error)
  } finally {
    didTry.value = true
    trying.value = false
  }
}

onMounted(() => {
  if (why.value === "desktop") return
  readPush().catch((error) => console.warn("Devices with notifications are not known:", error))
})
</script>
