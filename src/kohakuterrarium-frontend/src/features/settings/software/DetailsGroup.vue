<template>
  <SettingsGroup :title="t('software.install')" data-test="software-details">
    <SettingsRow v-for="row in rows" :key="row.label" :title="row.label" inline>
      <span class="font-mono kt-text-caption text-warm-600 dark:text-warm-300 text-right break-all">{{ row.value }}</span>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed } from "vue"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** What this installation is and runs on, for somebody who looks for a problem. */
const props = defineProps({ data: { type: Object, required: true } })
const { t } = useI18n()

function formatUptime(seconds) {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (hours > 0) return `${hours}h ${minutes}m`
  if (minutes > 0) return `${minutes}m ${seconds % 60}s`
  return `${seconds}s`
}

const rows = computed(() => {
  const { python, platform, install_kind: kind, paths, daemon } = props.data
  return [
    [t("about.installKind"), kind],
    [t("about.platform"), `${platform.system} ${platform.release} (${platform.machine})`],
    ["Python", `${python.version} (${python.implementation}, ${python.bits})`],
    ["venv", paths.venv],
    ["PID", String(daemon.pid)],
    [t("about.uptime"), formatUptime(daemon.uptime_seconds)],
    [t("about.mode"), daemon.mode],
    [t("about.labBind"), daemon.lab_bind],
  ]
    .filter(([, value]) => value)
    .map(([label, value]) => ({ label, value }))
})
</script>
