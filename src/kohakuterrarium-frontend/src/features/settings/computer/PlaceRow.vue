<template>
  <SettingsRow :title="t(`computer.place.${place.id}`)" :hint="t(`computer.place.${place.id}.hint`)" :status="status" :tone="tone" :data-place="place.id">
    <template v-if="isSeat" #detail><SeatPart :place="place" :busy="busy" @control="(name, value) => $emit('control', name, value)" /></template>
    <template v-else-if="place.id === 'windows.background'" #detail><PlaceFacts class="mt-1.5" :facts="['programs', 'yours', 'sound', 'unsaved'].map((fact) => t(`computer.background.fact.${fact}`))" /></template>
    <template v-else-if="place.id === 'macos.background' && place.status !== 'not_here'" #detail><MacPart :place="place" :busy="busy" @control="(name, value) => $emit('control', name, value)" /></template>
    <el-popconfirm v-if="!plain && ((place.status === 'ready' && place.installs) || HOLDS_SOMETHING.has(place.reason))" :title="clearing" width="280" @confirm="$emit('clear')">
      <template #reference>
        <KButton size="sm" variant="ghost" class="tight:-ml-2 tight:[@media(pointer:coarse)]:!-ml-4" :disabled="busy" data-action="clear">{{ t(isSeat ? "computer.seat.off" : "computer.clear") }}</KButton>
      </template>
    </el-popconfirm>
    <KButton v-if="place.status === 'can_set_up'" size="sm" :variant="first ? 'primary' : 'secondary'" :disabled="busy" data-action="set-up" :data-control="isSeat ? 'seat.open' : undefined" @click="$emit('set-up')">{{ t(isSeat ? "computer.seat.open" : "computer.setUp") }}</KButton>
    <a v-if="place.reason === 'runtime_missing'" :href="place.detail" target="_blank" rel="noopener noreferrer" class="kt-text-caption text-iolite dark:text-iolite-light">{{ t("computer.runtime.get") }}</a>
    <KButton v-else-if="place.status === 'ready' && place.reason" size="sm" :disabled="busy" data-action="set-up-again" @click="$emit('set-up')">{{ t(place.installs ? "computer.setUpAgain" : "computer.setUp") }}</KButton>
    <el-switch v-if="!plain && (place.status === 'ready' || place.chosen)" :model-value="place.chosen" :disabled="busy" :aria-label="t(`computer.place.${place.id}`)" @change="$emit('choose', $event)" />
  </SettingsRow>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import MacPart from "@/features/settings/computer/MacPart.vue"
import PlaceFacts from "@/features/settings/computer/PlaceFacts.vue"
import SeatPart from "@/features/settings/computer/SeatPart.vue"
import { stageText } from "@/features/settings/computer/stageText"
import { useI18n } from "@/platform/i18n/i18n"
import { sentences } from "@/platform/i18n/sentences"

/** One place: what kind of computer it is, what it still needs or could get, and its switch. */
/** `first`: the place to begin with has the filled button. `plain`: chosen elsewhere, so only what it needs. */
const props = defineProps({ place: { type: Object, required: true }, first: { type: Boolean, default: false }, plain: { type: Boolean, default: false }, busy: { type: Boolean, default: false } })
defineEmits(["choose", "set-up", "clear", "control"])

/** Reasons whose detail holds a command for the user. */
const TELLS_HOW = new Set(["programs_missing"])
/** Why a place has no sound, where a program that the user installs brings it. */
const HEARS_WITH_MORE = new Set(["sound_server_missing", "sound_recorder_missing"])
/** Not ready, and there is already something that was set up. */
const HOLDS_SOMETHING = new Set(["seat_closed", "permissions_missing"])

const { t } = useI18n()
const isSeat = computed(() => props.place.id === "windows.seat")
const clearing = computed(() => {
  if (isSeat.value) return t("computer.seat.off.confirm")
  return t(props.place.keeps === false ? "computer.clear.confirm.open" : "computer.clear.confirm")
})
/** Windows waits for the user, which is no matter of minutes. */
const asks = computed(() => /^asking /.test(props.place.detail))
const failed = computed(() => props.place.reason !== "runtime_missing" && ["can_set_up", "ready"].includes(props.place.status) && Boolean(props.place.detail))
const status = computed(() => {
  const { status: now, reason, detail, size_mb: size, walled, shared, deaf } = props.place
  const gigabytes = ((size || 0) / 1000).toFixed(1)
  if (now === "ready") {
    const newer = reason && t(`computer.reason.${reason}`, { size: gigabytes })
    return sentences(newer, shared && t("computer.shared"), !walled && t("computer.unwalled"), HEARS_WITH_MORE.has(deaf) && t(`computer.deaf.${deaf}`), failed.value && t("computer.failed", { detail: stageText(detail, t) }))
  }
  if (now === "setting_up") return sentences(!asks.value && t("computer.settingUp"), stageText(detail, t))
  if (failed.value) return t("computer.failed", { detail: stageText(detail, t) })
  const said = t(`computer.reason.${reason}`, { size: gigabytes })
  return TELLS_HOW.has(reason) ? sentences(said, detail) : said
})
const tone = computed(() => {
  if (failed.value) return "error"
  return props.place.status === "not_here" || (props.place.status === "ready" && !props.place.walled) ? "warn" : "muted"
})
</script>
