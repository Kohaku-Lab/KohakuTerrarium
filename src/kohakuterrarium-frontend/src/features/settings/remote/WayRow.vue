<template>
  <div :data-way="way.id">
    <SettingsRow :title="t(`remote.way.${way.id}`)" :hint="t(`remote.way.${way.id}.hint`)" :status="note" :tone="tone">
      <template v-if="way.experimental || way.address || settled || passes" #detail>
        <span v-if="way.experimental" class="chip-amber mt-1 inline-block" data-experimental>{{ t("remote.experimental") }}</span>
        <p v-if="passes" class="m-0 mt-1 kt-text-caption text-warm-500" data-stays>{{ t("remote.quickStays") }}</p>
        <div v-if="way.address" class="kt-text-caption mt-1 font-mono break-all select-all text-warm-700 dark:text-warm-200" data-address>{{ way.address }}</div>
        <KButton v-if="settled && !active" size="sm" variant="ghost" class="mt-1 -ml-2 !h-auto !whitespace-normal text-left" :disabled="remote.busy" data-action="forget" @click="forget">{{ devices ? t("remote.setup.againDevices", { n: devices }) : t("remote.setup.again") }}</KButton>
      </template>
      <KButton v-if="active" size="sm" :disabled="remote.busy" :data-control="forMachines ? `afar.close:${way.id}` : `way.close:${way.id}`" data-action="close" @click="forMachines ? remote.closeForMachines(way.id) : remote.close(way.id)">{{ t("remote.close") }}</KButton>
      <KButton v-else-if="way.download" size="sm" :disabled="remote.busy || downloading" :data-control="`way.download:${way.id}`" data-action="download" @click="remote.download(way.id)">{{ t("remote.download") }}</KButton>
      <KButton v-else-if="way.missing === 'setup_needed'" size="sm" :aria-expanded="settingUp" :data-control="`way.set-up:${way.id}`" data-action="set-up" @click="settingUp = !settingUp">{{ t("remote.setup.start") }}</KButton>
      <KButton v-else size="sm" :variant="other ? 'secondary' : 'primary'" :disabled="remote.busy || Boolean(way.missing)" :data-control="forMachines ? `afar.open:${way.id}` : `way.open:${way.id}`" data-action="open" @click="forMachines ? remote.openForMachines(way.id) : remote.open(way.id)">{{ t("remote.open") }}</KButton>
    </SettingsRow>
    <SharedAddress v-if="mine" class="px-4 pb-3" :way="way" />
    <WaySetup v-if="way.missing === 'setup_needed' && (settingUp || way.setup.busy)" :way="way" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import { aboutDownload, megabytes } from "@/features/settings/remote/program"
import SharedAddress from "@/features/settings/remote/SharedAddress.vue"
import { stateKey } from "@/features/settings/remote/stateKey"
import WaySetup from "@/features/settings/remote/WaySetup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { activeOf, openingOf } from "@/state/remote/openings"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"

/** One way other devices, or with `forMachines` other machines, can reach this computer: its program, its switch, what became of it. */
const props = defineProps({ way: { type: Object, required: true }, forMachines: { type: Boolean, default: false } })

/** What still has to be done; no fault. */
const TO_DO = ["program_missing", "setup_needed", "ngrok_missing"]

const { t } = useI18n()
const remote = useRemoteAccessStore()

const side = computed(() => (props.forMachines ? remote.status.machines : remote.status))
/** What became of this way, once somebody opened it. */
const mine = computed(() => openingOf(side.value, props.way.id))
const active = computed(() => Boolean(mine.value) && mine.value.state !== "closed")
const waiting = computed(() => active.value && mine.value.state === "waiting")
/** A paired device looks at its own way in. */
const cutsOff = computed(() => !props.forMachines && remote.cameBy === props.way.id && mine.value?.state === "open")
/** Devices came in by an address that ends when it is closed. */
const passes = computed(() => !props.forMachines && props.way.id === "cloudflare_quick" && active.value)
const other = computed(() => activeOf(side.value).length > 0)
const downloading = computed(() => typeof props.way.download?.done === "number")
const settled = computed(() => props.way.fixed && !props.way.setup)
/** How many paired devices go with the address. */
const devices = computed(() => remote.status.devices.filter((device) => (device.places || [device.place]).includes(props.way.address)).length)
const settingUp = ref(false)

const reason = computed(() => props.way.download?.reason || mine.value?.reason || props.way.missing)
const note = computed(() => {
  if (waiting.value && reason.value === "open_elsewhere") return t("remote.reason.open_elsewhere")
  if (active.value && props.forMachines && mine.value.state === "open") return t("afar.state.open")
  if (active.value) return t(cutsOff.value ? "remote.state.openHere" : stateKey(mine.value.state, props.way.id))
  if (downloading.value) return t("remote.download.progress", { done: megabytes(props.way.download.done), size: megabytes(props.way.download.size) })
  if (reason.value === "program_missing" && props.way.download) return aboutDownload(props.way.download, t)
  return reason.value ? t(`remote.reason.${reason.value}`, { detail: mine.value?.reason_detail }) : ""
})
const tone = computed(() => {
  if (waiting.value) return "warn"
  if (active.value) return mine.value.state === "open" ? "ok" : "muted"
  if (downloading.value || TO_DO.includes(reason.value)) return "muted"
  return reason.value === "fingerprint_wrong" ? "error" : "warn"
})

async function forget() {
  settingUp.value = true
  await remote.forgetSetup(props.way.id)
}
</script>
