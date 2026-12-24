<template>
  <SettingsGroup v-if="paths" data-place="folders" data-test="settings-folders" :title="t('files.where')">
    <SettingsRow v-for="name in FOLDERS" :key="name" :title="t(`files.where.${name}`)" inline>
      <template #detail>
        <div class="mt-0.5 font-mono kt-text-caption text-warm-600 dark:text-warm-300 break-all">{{ paths[name] }}</div>
      </template>
      <KButton size="sm" variant="ghost" icon="i-carbon-copy" :aria-label="`${t('cluster.wizard.copy')}: ${t(`files.where.${name}`)}`" @click="copy(paths[name])" />
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { configAPI } from "@/platform/api/api"
import { copyText } from "@/platform/clipboard/clipboard"
import { useI18n } from "@/platform/i18n/i18n"

/** The folders of KT on the computer that runs it. */
const FOLDERS = ["sessions", "packages", "logs", "home"]

const { t } = useI18n()
const paths = ref(null)

async function copy(path) {
  try {
    await copyText(path)
    ElMessage.success(t("setup.copied"))
  } catch {
    ElMessage.warning(t("files.copyFailed"))
  }
}

onMounted(async () => {
  try {
    paths.value = (await configAPI.getDiagnostics()).paths
  } catch {
    /* A server that does not tell them shows none. */
  }
})
</script>
