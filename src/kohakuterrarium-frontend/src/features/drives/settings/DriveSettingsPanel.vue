<template>
  <div class="flex flex-col gap-3" data-test="drive-settings">
    <div class="flex items-center gap-2 empty:hidden">
      <SitePicker :model-value="store.node" :label="t('driveSettings.machine')" @update:model-value="store.setNode($event)" />
    </div>
    <SettingsGroup :title="t('drive.title')" :description="t('driveSettings.intro')">
      <p v-if="store.loading && !store.draft" class="m-0 px-4 py-3 kt-text-body text-warm-500">{{ t("common.loading") }}</p>
      <SettingsRow v-else-if="store.error" :title="t('driveSettings.notLoaded')" :status="store.error" tone="error">
        <KButton data-test="drive-again" @click="store.load()">{{ t("driveSettings.again") }}</KButton>
      </SettingsRow>
      <template v-else-if="store.draft">
        <SettingsRow v-if="store.parseError" :title="t('driveSettings.broken')" :hint="t('driveSettings.broken.hint')" :status="store.parseError" tone="error" data-test="drive-broken" />
        <SettingsRow :title="t('driveSettings.on')" :status="outcome.text" :tone="outcome.tone" inline>
          <el-switch :model-value="store.runtimeEnabled" :aria-label="t('driveSettings.on')" data-test="drive-runtime" @change="change(() => store.setRuntimeEnabled($event))" />
        </SettingsRow>
        <template v-if="store.runtimeEnabled">
          <DriveRegistrationCard v-for="reg in store.registrationView" :key="reg.name" :reg="reg" @toggle="change(() => store.toggleRegistration(reg.name, $event))" @update-wake="change(() => store.setRegistrationWake(reg.name, $event))" @update-option="(key, value) => change(() => store.setRegistrationOption(reg.name, key, value))" />
        </template>
      </template>
    </SettingsGroup>

    <el-collapse v-if="store.draft && store.runtimeEnabled" class="tuning kt-v2-card overflow-hidden">
      <el-collapse-item v-for="part in NUMBERS" :key="part.name" :title="t(`driveSettings.${part.name}`)" :name="part.name">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
          <NumberField v-for="{ key, ...bounds } in part.fields" :key="key" :model-value="numbersOf(part)[key]" :label="t(`driveSettings.field.${key}`)" v-bind="bounds" @update:model-value="change(() => (numbersOf(part)[key] = $event))" />
        </div>
      </el-collapse-item>
    </el-collapse>
  </div>
</template>

<script setup>
import { computed, onMounted } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import SitePicker from "@/features/cluster/SitePicker.vue"
import NumberField from "@/features/drives/settings/DriveNumberField.vue"
import DriveRegistrationCard from "@/features/drives/settings/DriveRegistrationCard.vue"
import { useDriveSettingsStore } from "@/features/drives/store/driveSettings"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Whether creatures may have Drives, which kinds, and how many; every change is saved and holds at once. */
const NUMBERS = [
  {
    name: "amounts",
    fields: [
      { key: "max_active_per_creature", min: 1 },
      { key: "max_pending_per_graph", min: 1 },
      { key: "max_consecutive_drive_turns", min: 1 },
      { key: "dispatcher_concurrency", min: 1 },
    ],
  },
  {
    name: "retry",
    fields: [
      { key: "max_attempts", min: 1 },
      { key: "initial_backoff_s", min: 0, step: 0.5 },
      { key: "max_backoff_s", min: 0 },
      { key: "jitter", min: 0, max: 1, step: 0.05 },
    ],
  },
  {
    name: "sizes",
    fields: ["spec_max_bytes", "presentation_max_bytes", "metadata_max_bytes", "evidence_max_bytes"].map((key) => ({ key, min: 1, step: 1024 })),
  },
]

const store = useDriveSettingsStore()
const { t } = useI18n()
const numbersOf = ({ name }) => (name === "retry" ? store.draft.runtime.retry : store.draft.runtime)

/** What became of the last change, where it is not simply done. */
const outcome = computed(() => {
  if (store.refused) return { text: store.refused, tone: "error" }
  const { result, warnings } = store.applied || {}
  if (result === "restart_required") return { text: t("driveSettings.afterRestart"), tone: "warn" }
  if (result === "rejected") return { text: [t("driveSettings.notApplied"), ...(warnings || [])].join(" "), tone: "error" }
  return { text: (warnings || []).join(" "), tone: "warn" }
})

async function change(edit) {
  edit()
  const done = await store.commit()
  if (done === "changed") ElMessage.warning(t("driveSettings.changedElsewhere"))
  else if (done === "done" && store.applied?.result === "applied_live") ElMessage.success(t("settings.sessionSummary.saved"))
}

onMounted(() => store.draft || store.loading || store.load())
useServerChanged(["settings"], store.follow)
</script>

<style scoped>
.tuning {
  border: 1px solid var(--v2-line);
  --el-collapse-header-bg-color: transparent;
  --el-collapse-content-bg-color: transparent;
}
.tuning :deep(.el-collapse-item:last-child > *) {
  border-bottom: 0;
}
.tuning :deep(.el-collapse-item__header) {
  font-size: var(--kt-fs-body);
  padding-inline: 1rem;
}
.tuning :deep(.el-collapse-item__content) {
  padding-inline: 1rem;
  padding-bottom: 0.75rem;
}
</style>
