<template>
  <SectionShell :title="t('settings.section.software')" :hint="t('settings.desc.software')" :error="update.error.value" bare>
    <div class="flex flex-col gap-6" data-test="software-section">
      <VersionCard :update="update" :diagnostics="diagnostics" />
      <UpdateLine class="kt-v2-card min-h-11 !px-5 max-md:!px-3" />
      <template v-if="auth.mayChangeHost">
        <UpdateSettingsGroup :update="update" />
        <AdvancedUpdateGroup :update="update" />
      </template>
      <DetailsGroup :data="diagnostics" :loading="loading" :error="diagnosticsError" @reload="reload" />
    </div>
  </SectionShell>
</template>

<script setup>
import { ref } from "vue"

import UpdateLine from "@/components/chrome/update/UpdateLine.vue"
import SectionShell from "@/components/session-v2/settings/SectionShell.vue"
import AdvancedUpdateGroup from "@/components/settings/software/AdvancedUpdateGroup.vue"
import DetailsGroup from "@/components/settings/software/DetailsGroup.vue"
import UpdateSettingsGroup from "@/components/settings/software/UpdateSettingsGroup.vue"
import VersionCard from "@/components/settings/software/VersionCard.vue"
import { useAppUpdate } from "@/composables/useAppUpdate"
import { useAuthStore } from "@/stores/auth"
import { configAPI } from "@/utils/api"
import { useI18n } from "@/utils/i18n"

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
