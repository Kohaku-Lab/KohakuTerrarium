<template>
  <template v-if="why !== 'desktop'">
    <SettingsRow v-if="why !== 'app'" data-push-row :title="t('settings.push.title')" :hint="hint" :status="status" :tone="tone" :inline="!why && !push.failed">
      <KButton v-if="leadsToRemote" size="sm" data-push-remote @click="openSettingsSection('remote')">{{ t("settings.push.openRemote") }}</KButton>
      <el-switch v-else-if="!why" data-push-switch :model-value="push.on" :loading="push.busy" @change="turn" />
    </SettingsRow>
    <template v-if="push.on && !why">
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
import { computed, onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useGivenStore } from "@/features/canvas/giving/given"
import { choose, push, readPush, removeDevice, switchPushOff, switchPushOn, thisDevice, tryPush, whyNoPush } from "@/features/attention/push/push"
import { keepRenewed } from "@/features/attention/push/renew"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { apiErrorDetail } from "@/platform/api/apiErrors"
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

const hint = computed(() => {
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
