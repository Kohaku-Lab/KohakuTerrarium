<template>
  <SettingsGroup data-place="updates" :title="t('software.updates.title')" data-test="software-update-settings">
    <SettingsRow :title="t('software.mode.title')" :hint="hasDesktopHost() ? t('software.mode.app') : ''">
      <el-select :model-value="update.form.updateMode" size="small" class="!w-56" data-test="update-mode" @change="(value) => update.edit({ updateMode: value })">
        <el-option v-for="mode in UPDATE_MODES" :key="mode" :value="mode" :label="t(`software.mode.${mode}`)" />
      </el-select>
    </SettingsRow>
    <SettingsRow :title="t('software.channel.title')" :hint="channelHint">
      <Segments :model-value="update.form.channel" :options="channelOptions" :label="t('software.channel.title')" data-test="update-channel" @update:model-value="(value) => update.edit({ channel: value })" />
    </SettingsRow>
    <SettingsRow :title="t('software.keep.title')" :hint="t('software.keep.hint')">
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
