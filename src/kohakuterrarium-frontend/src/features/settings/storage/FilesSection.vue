<template>
  <SectionShell :title="t('settings.section.storage')" :hint="t('settings.desc.storage')" bare>
    <div class="flex flex-col gap-6" data-test="settings-files">
      <PhoneFoldersGroup />
      <FoldersGroup v-if="auth.mayChangeHost" />
      <SpaceGroup ref="space" />
      <DeletedGroup @deleted="space?.load()" />
      <PeopleSpaceGroup v-if="auth.isAdmin" />
      <LeftFilesGroup @deleted="space?.load()" />
      <template v-if="auth.mayChangeHost">
        <LogFilesGroup />
        <SettingsFold :inside="[t('files.settings')]" :places="['config-files']"><AdvancedPanel data-place="config-files" /></SettingsFold>
      </template>
    </div>
  </SectionShell>
</template>

<script setup>
import { ref } from "vue"

import SectionShell from "@/design/settings/SectionShell.vue"
import SettingsFold from "@/features/settings/layout/SettingsFold.vue"
import AdvancedPanel from "@/features/settings/sections/AdvancedPanel.vue"
import DeletedGroup from "@/features/settings/storage/DeletedGroup.vue"
import FoldersGroup from "@/features/settings/storage/FoldersGroup.vue"
import LeftFilesGroup from "@/features/settings/storage/LeftFilesGroup.vue"
import LogFilesGroup from "@/features/settings/storage/LogFilesGroup.vue"
import PeopleSpaceGroup from "@/features/settings/storage/PeopleSpaceGroup.vue"
import PhoneFoldersGroup from "@/features/settings/storage/PhoneFoldersGroup.vue"
import SpaceGroup from "@/features/settings/storage/SpaceGroup.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** Settings: where KT keeps its files, and what of them may go. */
const { t } = useI18n()
const auth = useAuthStore()
const space = ref(null)
</script>
