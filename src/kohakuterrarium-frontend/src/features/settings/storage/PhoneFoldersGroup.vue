<template>
  <SettingsGroup v-if="shown" data-place="phone-folders" data-test="settings-phone-folders" :title="t('phoneFolders.title')">
    <SettingsRow :title="t('phoneFolders.row')" :hint="t('phoneFolders.hint')" :status="t('phoneFolders.uninstall')">
      <KButton size="sm" icon="i-carbon-folder" data-test="phone-folders-open" @click="openPhoneFiles(t)">{{ t("phoneFiles.open") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { openPhoneFiles, phoneShowsFiles } from "@/features/files/phoneFiles"
import { useI18n } from "@/platform/i18n/i18n"

/** On a phone that runs KT: how to reach what creatures write, and that it goes with the app. */
const { t } = useI18n()
const shown = phoneShowsFiles()
</script>
