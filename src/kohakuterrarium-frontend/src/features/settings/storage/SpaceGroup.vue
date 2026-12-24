<template>
  <SettingsGroup v-if="disk?.total_bytes" data-place="disk-space" :title="t('settings.space.title')" data-test="disk-space">
    <SettingsRow :title="t('shell.stats.savedSessions')" :hint="t('settings.space.hint')" :status="t('settings.old.sessions', { n: disk.count, size: formatBytes(disk.total_bytes) })">
      <template #detail>
        <dl class="mt-2 grid grid-cols-[max-content_auto] gap-x-4 gap-y-1 kt-text-caption">
          <template v-for="part in parts" :key="part.name">
            <dt class="text-warm-500">{{ t(`shell.stats.${part.name}`) }}</dt>
            <dd class="text-warm-700 dark:text-warm-300 tabular-nums">{{ formatBytes(part.bytes) }}</dd>
          </template>
        </dl>
      </template>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed, onActivated, onMounted, ref } from "vue"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { statsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** What saved sessions take on the disk, and of what kind it is. `load` reads it again. */
const { t } = useI18n()
const disk = ref(null)

const parts = computed(() =>
  [
    { name: "sessionData", bytes: disk.value.session_bytes },
    { name: "oldFiles", bytes: disk.value.old_bytes },
    { name: "searchIndexes", bytes: disk.value.search_bytes },
    { name: "generatedMedia", bytes: disk.value.artifacts_bytes },
  ].filter((part) => part.bytes),
)

async function load() {
  try {
    disk.value = await statsAPI.diskUsage()
  } catch {
    /* A server that does not tell it shows none. */
  }
}
defineExpose({ load })
onMounted(load)
onActivated(load)
</script>
