<template>
  <SectionShell :title="t('settings.section.software')" :hint="t('settings.desc.software')" :error="update.error.value" bare>
    <div class="flex flex-col gap-6" data-test="software-section">
      <VersionCard :update="update" :diagnostics="diagnostics" />
      <UpdateLine class="kt-v2-card min-h-11 !px-5 tight:!px-3" />
      <NewerAppLine in-settings />
      <template v-if="auth.mayChangeHost">
        <UpdateSettingsGroup v-if="update.managed.value" :update="update" />
        <DownloadSourcesGroup />
        <DiagnosticsActions :data="diagnostics" :error="diagnosticsError" />
        <SettingsFold v-if="update.managed.value || diagnostics" :inside="[update.managed.value && t('software.updates.title'), t('software.install')]" :places="['update-source']">
          <AdvancedUpdateGroup v-if="update.managed.value" :update="update" />
          <DetailsGroup v-if="diagnostics" :data="diagnostics" />
        </SettingsFold>
      </template>
      <PhonePrograms />
    </div>
  </SectionShell>
</template>

<script setup>
import { ref, watch } from "vue"

import NewerAppLine from "@/features/update/NewerAppLine.vue"
import UpdateLine from "@/features/update/UpdateLine.vue"
import { useNewerAppStore } from "@/features/update/newerApp"
import SectionShell from "@/design/settings/SectionShell.vue"
import SettingsFold from "@/features/settings/layout/SettingsFold.vue"
import AdvancedUpdateGroup from "@/features/settings/software/AdvancedUpdateGroup.vue"
import DetailsGroup from "@/features/settings/software/DetailsGroup.vue"
import DownloadSourcesGroup from "@/features/settings/software/DownloadSourcesGroup.vue"
import DiagnosticsActions from "@/features/settings/software/DiagnosticsActions.vue"
import PhonePrograms from "@/features/settings/software/PhonePrograms.vue"
import UpdateSettingsGroup from "@/features/settings/software/UpdateSettingsGroup.vue"
import VersionCard from "@/features/settings/software/VersionCard.vue"
import { useAppUpdate } from "@/features/update/useAppUpdate"
import { useAuthStore } from "@/platform/hosts/auth"
import { configAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const auth = useAuthStore()
const update = useAppUpdate()
const newer = useNewerAppStore()
const diagnostics = ref(null)
const diagnosticsError = ref("")

// Asked for the newest release, the page asks for the newest app around it too.
watch(
  () => update.probe.checkedAt,
  () => void newer.load({ asked: true }),
)

async function load() {
  try {
    diagnostics.value = await configAPI.getDiagnostics()
  } catch (err) {
    diagnosticsError.value = err?.response?.data?.detail || err?.message || t("software.loadFailed")
  }
}

load()
</script>
