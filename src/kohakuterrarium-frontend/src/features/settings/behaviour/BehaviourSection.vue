<template>
  <SectionShell :title="t('settings.section.runtime')" :hint="t('settings.desc.runtime')" bare>
    <div class="flex flex-col gap-6" data-test="settings-behaviour">
      <ApprovalsGroup v-if="auth.mayChangeHost" />
      <SettingsGroup data-place="open-file">
        <SettingsRow data-test="settings-open-file" :title="t('settings.workspace.openFile')" :hint="t('settings.workspace.openFileHint')" inline>
          <el-switch :model-value="tellsOpenFile" :aria-label="t('settings.workspace.openFile')" @change="tellsOpenFile = $event" />
        </SettingsRow>
      </SettingsGroup>
      <template v-if="auth.mayChangeHost">
        <SpawnSettingsPanel />
        <AttentionSettingsPanel />
        <RestartCreatures />
        <SettingsFold :inside="[t('settings.sessionSummary.title'), t('settings.imageContext.title'), t('settings.node.title'), t('drive.title')]" :places="['session-summary', 'image-context', 'node', 'drives']">
          <SessionSummaryPanel />
          <ImageContextGroup />
          <NodeSettingsPanel />
          <DriveSettingsPanel data-place="drives" />
        </SettingsFold>
      </template>
    </div>
  </SectionShell>
</template>

<script setup>
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import DriveSettingsPanel from "@/features/drives/settings/DriveSettingsPanel.vue"
import { tellsOpenFile } from "@/features/session/model/files/reference/tellsOpenFile"
import SectionShell from "@/features/session/settings/SectionShell.vue"
import AttentionSettingsPanel from "@/features/settings/AttentionSettingsPanel.vue"
import ImageContextGroup from "@/features/settings/behaviour/ImageContextGroup.vue"
import RestartCreatures from "@/features/settings/behaviour/RestartCreatures.vue"
import SettingsFold from "@/features/settings/layout/SettingsFold.vue"
import NodeSettingsPanel from "@/features/settings/NodeSettingsPanel.vue"
import SessionSummaryPanel from "@/features/settings/sections/SessionSummaryPanel.vue"
import SpawnSettingsPanel from "@/features/settings/SpawnSettingsPanel.vue"
import ApprovalsGroup from "@/features/setup/settings/ApprovalsGroup.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** Settings: how creatures behave, first what everybody may want to choose. */
const { t } = useI18n()
const auth = useAuthStore()
</script>
