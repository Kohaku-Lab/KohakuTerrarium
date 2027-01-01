<template>
  <SettingsGroup data-place="updates" :title="t('software.updates.title')" data-test="software-update-settings">
    <SettingsRow :title="t('software.mode.title')" :hint="modeHint">
      <el-select :model-value="mode" size="small" class="!w-56" data-test="update-mode" @change="(value) => update.edit({ updateMode: value })">
        <el-option v-for="one in modes" :key="one" :value="one" :label="t(`software.mode.${one}`)" />
      </el-select>
    </SettingsRow>
    <SettingsRow v-if="update.managed.value" :title="t('software.channel.title')" :hint="channelHint">
      <Segments :model-value="update.form.channel" :options="channelOptions" :label="t('software.channel.title')" data-test="update-channel" @update:model-value="(value) => update.edit({ channel: value })" />
    </SettingsRow>
    <SettingsRow v-if="update.managed.value" :title="t('software.keep.title')" :hint="t('software.keep.hint')">
      <el-select :model-value="update.form.keepVersions" size="small" class="!w-24" data-test="update-keep" @change="(value) => update.edit({ keepVersions: value })">
        <el-option v-for="count in keepOptions" :key="count" :value="count" :label="String(count)" />
      </el-select>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed } from "vue"

import Segments from "@/design/choice/Segments.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { UPDATE_CHANNELS, UPDATE_MODES } from "@/features/update/useAppUpdate"
import { hasDesktopHost } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({ update: { type: Object, required: true } })
const { t } = useI18n()

// A KT that pip, git or a package manager updates installs nothing at its start.
const modes = computed(() => UPDATE_MODES.filter((one) => props.update.managed.value || one !== "auto-on-launch"))
const mode = computed(() => (modes.value.includes(props.update.form.updateMode) ? props.update.form.updateMode : "notify-on-launch"))
const modeHint = computed(() => {
  const packages = t(mode.value === "manual" ? "software.mode.nothing" : "software.mode.packages")
  return props.update.managed.value && hasDesktopHost() ? `${packages} ${t("software.mode.app")}` : packages
})

const channelOptions = computed(() => UPDATE_CHANNELS.map((value) => ({ id: value, label: t(`software.channel.${value}`) })))

// A number written into the settings file is offered too.
const keepOptions = computed(() => [...new Set([1, 2, 3, 5, props.update.form.keepVersions])].sort((a, b) => a - b))

// The probe reports the latest release of the channel that is followed: under "stable" a
// candidate follows another one.
const channelHint = computed(() => {
  const chosen = props.update.form.channel
  const description = t(`software.channel.${chosen}.desc`)
  if (props.update.channel.value !== chosen) return `${description} ${t("software.channel.candidate", { version: props.update.state.active?.version })}`
  const latest = props.update.probe.latest
  return latest ? `${description} · ${t("software.latest", { version: latest })}` : description
})
</script>
