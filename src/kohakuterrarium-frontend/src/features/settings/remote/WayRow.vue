<template>
  <div :data-way="way.id">
    <SettingsRow :title="t(`remote.way.${way.id}`)" :hint="t(`remote.way.${way.id}.hint`)" :status="note" :tone="tone">
      <template v-if="way.experimental || way.address || settled" #detail>
        <span v-if="way.experimental" class="chip-amber mt-1 inline-block" data-experimental>{{ t("remote.experimental") }}</span>
        <div v-if="way.address" class="kt-text-caption mt-1 font-mono break-all select-all text-warm-700 dark:text-warm-200" data-address>{{ way.address }}</div>
        <KButton v-if="settled && !active" size="sm" variant="ghost" class="mt-1 -ml-2 !h-auto !whitespace-normal text-left" :disabled="remote.busy" data-action="forget" @click="forget">{{ devices ? t("remote.setup.againDevices", { n: devices }) : t("remote.setup.again") }}</KButton>
      </template>
      <KButton v-if="active" size="sm" :disabled="remote.busy" :data-control="`way.close:${way.id}`" data-action="close" @click="remote.close()">{{ t("remote.close") }}</KButton>
      <KButton v-else-if="way.download" size="sm" :disabled="remote.busy || downloading" :data-control="`way.download:${way.id}`" data-action="download" @click="download">{{ t("remote.download") }}</KButton>
      <KButton v-else-if="way.missing === 'setup_needed'" size="sm" :aria-expanded="settingUp" :data-control="`way.set-up:${way.id}`" data-action="set-up" @click="settingUp = !settingUp">{{ t("remote.setup.start") }}</KButton>
      <KButton v-else size="sm" :variant="other ? 'secondary' : 'primary'" :disabled="remote.busy || Boolean(way.missing)" :data-control="`way.open:${way.id}`" data-action="open" @click="remote.open(way.id)">{{ t("remote.open") }}</KButton>
    </SettingsRow>
    <WaySetup v-if="way.missing === 'setup_needed' && (settingUp || way.setup.busy)" :way="way" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessageBox } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import WaySetup from "@/features/settings/remote/WaySetup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"

/** One way other devices can reach this computer: its program, its switch, what became of it. */
const props = defineProps({ way: { type: Object, required: true } })

const ALARMING = ["not_protected", "fingerprint_wrong"]
/** What still has to be done; no fault. */
const TO_DO = ["program_missing", "setup_needed", "ngrok_missing"]

const { t } = useI18n()
const remote = useRemoteAccessStore()

const mine = computed(() => remote.status.way === props.way.id)
const active = computed(() => mine.value && remote.status.state !== "closed")
const waiting = computed(() => active.value && remote.status.state === "waiting")
/** A paired device looks at its own way in. */
const cutsOff = computed(() => remote.self.device && remote.status.state === "open")
const other = computed(() => remote.status.state !== "closed")
const downloading = computed(() => typeof props.way.download?.done === "number")
const settled = computed(() => props.way.fixed && !props.way.setup)
/** How many paired devices go with the address. */
const devices = computed(() => remote.status.devices.filter((device) => device.place === props.way.address).length)
const settingUp = ref(false)
const megabytes = (bytes) => Math.round(bytes / 1e6)

const reason = computed(() => props.way.download?.reason || (mine.value && remote.status.reason) || props.way.missing)
const note = computed(() => {
  if (waiting.value && reason.value === "open_elsewhere") return t("remote.reason.open_elsewhere")
  if (active.value) return t(`remote.state.${cutsOff.value ? "openHere" : remote.status.state}`)
  if (downloading.value) return t("remote.download.progress", { done: megabytes(props.way.download.done), size: megabytes(props.way.download.size) })
  return reason.value ? t(`remote.reason.${reason.value}`, { detail: remote.status.reason_detail }) : ""
})
const tone = computed(() => {
  if (waiting.value) return "warn"
  if (active.value) return remote.status.state === "open" ? "ok" : "muted"
  if (downloading.value || TO_DO.includes(reason.value)) return "muted"
  return ALARMING.includes(reason.value) ? "error" : "warn"
})

async function download() {
  const { name, source, size } = props.way.download
  try {
    await ElMessageBox.confirm(t("remote.download.confirm", { name, source, size: megabytes(size) }), t("remote.download.title"), { confirmButtonText: t("remote.download"), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  await remote.download(props.way.id)
}

async function forget() {
  settingUp.value = true
  await remote.forgetSetup(props.way.id)
}
</script>
