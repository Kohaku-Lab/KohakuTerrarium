<template>
  <SectionShell :title="t('settings.section.software')" :hint="t('settings.desc.software')" :error="update.error.value" bare>
    <div class="flex flex-col gap-6" data-test="software-section">
      <VersionCard :update="update" :diagnostics="diagnostics" />
      <UpdateLine class="kt-v2-card min-h-11 !px-5 max-md:!px-3" />
      <template v-if="auth.mayChangeHost">
        <template v-if="!update.state.package && !update.state.container">
          <UpdateSettingsGroup :update="update" />
          <AdvancedUpdateGroup :update="update" />
        </template>
        <LogFilesGroup />
        <DetailsGroup data-place="details" :data="diagnostics" :loading="loading" :error="diagnosticsError" @reload="reload" />
      </template>
    </div>
  </SectionShell>
</template>

<script setup>
import { ref } from "vue"

import UpdateLine from "@/features/shell/update/UpdateLine.vue"
import SectionShell from "@/features/session/settings/SectionShell.vue"
import AdvancedUpdateGroup from "@/features/settings/software/AdvancedUpdateGroup.vue"
import DetailsGroup from "@/features/settings/software/DetailsGroup.vue"
import LogFilesGroup from "@/features/settings/software/LogFilesGroup.vue"
import UpdateSettingsGroup from "@/features/settings/software/UpdateSettingsGroup.vue"
import VersionCard from "@/features/settings/software/VersionCard.vue"
import { useAppUpdate } from "@/features/shell/update/useAppUpdate"
import { useAuthStore } from "@/platform/hosts/auth"
import { configAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const auth = useAuthStore()
const update = useAppUpdate()
const diagnostics = ref(null)
const loading = ref(false)
const diagnosticsError = ref("")

async function reload() {
  loading.value = true
  diagnosticsError.value = ""
  try {
    diagnostics.value = await configAPI.getDiagnostics()
  } catch (err) {
    diagnosticsError.value = err?.response?.data?.detail || err?.message || t("software.loadFailed")
  } finally {
    loading.value = false
  }
}

reload()
</script>
