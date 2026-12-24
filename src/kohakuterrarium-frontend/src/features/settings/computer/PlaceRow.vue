<template>
  <SettingsRow :title="t(`computer.place.${place.id}`)" :hint="t(`computer.place.${place.id}.hint`)" :status="status" :tone="tone" :data-place="place.id">
    <el-popconfirm v-if="place.status === 'ready' && place.installs" :title="t(place.keeps === false ? 'computer.clear.confirm.open' : 'computer.clear.confirm')" width="280" @confirm="$emit('clear')">
      <template #reference>
        <KButton size="sm" variant="ghost" class="tight:-ml-2 tight:[@media(pointer:coarse)]:!-ml-4" :disabled="busy" data-action="clear">{{ t("computer.clear") }}</KButton>
      </template>
    </el-popconfirm>
    <KButton v-if="place.status === 'can_set_up'" size="sm" variant="primary" :disabled="busy" data-action="set-up" @click="$emit('set-up')">{{ t("computer.setUp") }}</KButton>
    <a v-if="place.reason === 'runtime_missing'" :href="place.detail" target="_blank" rel="noopener noreferrer" class="kt-text-caption text-iolite dark:text-iolite-light">{{ t("computer.runtime.get") }}</a>
    <KButton v-else-if="place.status === 'ready' && place.reason" size="sm" :disabled="busy" data-action="set-up-again" @click="$emit('set-up')">{{ t(place.installs ? "computer.setUpAgain" : "computer.setUp") }}</KButton>
    <el-switch v-if="place.status === 'ready' || place.chosen" :model-value="place.chosen" :disabled="busy" :aria-label="t(`computer.place.${place.id}`)" @change="$emit('choose', $event)" />
  </SettingsRow>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { stageText } from "@/features/settings/computer/stageText"
import { useI18n } from "@/platform/i18n/i18n"

/** One place: what kind of computer it is, what it still needs or could get, and its switch. */
const props = defineProps({ place: { type: Object, required: true }, busy: { type: Boolean, default: false } })
defineEmits(["choose", "set-up", "clear"])

/** Reasons whose detail holds a command for the user. */
const TELLS_HOW = new Set(["programs_missing"])

const { t } = useI18n()
const failed = computed(() => props.place.reason !== "runtime_missing" && ["can_set_up", "ready"].includes(props.place.status) && Boolean(props.place.detail))
const status = computed(() => {
  const { status: now, reason, detail, size_mb: size, walled, shared } = props.place
  const gigabytes = ((size || 0) / 1000).toFixed(1)
  if (now === "ready") {
    const newer = reason && t(`computer.reason.${reason}`, { size: gigabytes })
    return [newer, shared && t("computer.shared"), !walled && t("computer.unwalled"), failed.value && t("computer.failed", { detail })].filter(Boolean).join(" ")
  }
  if (now === "setting_up") return [t("computer.settingUp"), stageText(detail, t)].filter(Boolean).join(" ")
  if (failed.value) return t("computer.failed", { detail })
  const said = t(`computer.reason.${reason}`, { size: gigabytes })
  return TELLS_HOW.has(reason) ? `${said} ${detail}` : said
})
const tone = computed(() => {
  if (failed.value) return "error"
  return props.place.status === "not_here" || (props.place.status === "ready" && !props.place.walled) ? "warn" : "muted"
})
</script>
