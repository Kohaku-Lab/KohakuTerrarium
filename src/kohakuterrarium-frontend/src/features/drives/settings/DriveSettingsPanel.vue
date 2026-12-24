<template>
  <div class="drive-settings flex flex-col gap-3">
    <header>
      <h3 class="kt-text-micro uppercase tracking-wider text-warm-500">{{ t("drive.title") }}</h3>
      <p class="kt-text-caption text-warm-500 mt-0.5">{{ t("settings.drive.intro") }}</p>
    </header>

    <!-- Target node (self-hides in standalone mode) -->
    <div class="flex items-center gap-2 empty:hidden">
      <SitePicker :model-value="store.node" :label="t('settings.drive.targetNode')" @update:model-value="onNodeChange" />
      <span v-if="store.node && store.node !== '_host'" class="kt-text-caption text-amber-shadow dark:text-amber-light">{{ t("settings.drive.nodeNote") }}</span>
    </div>

    <div v-if="store.loading" class="text-warm-400 kt-text-body py-6 text-center">{{ t("settings.drive.loading") }}</div>
    <div v-else-if="store.error" class="kt-v2-card p-4 !border-coral/50">
      <p class="kt-text-body text-warm-600 dark:text-warm-400">{{ store.error }}</p>
      <el-button size="small" class="mt-2" @click="store.load()">{{ t("settings.drive.retry") }}</el-button>
    </div>

    <template v-else-if="store.draft">
      <!-- Malformed drive-settings.yaml -->
      <div v-if="store.parseError" class="kt-v2-card p-3 !border-coral/50">
        <div class="flex items-center gap-2 text-coral-shadow dark:text-coral-light kt-text-body font-medium"><span class="i-carbon-warning-alt" /> {{ t("settings.drive.parseErrorTitle") }}</div>
        <p class="kt-text-caption text-warm-500 mt-1 font-mono">{{ store.parseError }}</p>
        <p class="kt-text-caption text-warm-500 mt-1">{{ t("settings.drive.parseErrorHint") }}</p>
      </div>

      <!-- Stale-revision conflict (409) -->
      <div v-if="store.conflict" class="kt-v2-card p-3 !border-amber/50">
        <div class="flex items-center gap-2 text-amber-shadow dark:text-amber-light kt-text-body font-medium"><span class="i-carbon-warning" /> {{ conflictMessage }}</div>
        <p class="kt-text-caption text-warm-500 mt-1">
          {{ t("settings.drive.conflictRevBefore") }} <span class="font-mono">{{ shortRev(store.conflict.serverRevision) }}</span
          >{{ t("settings.drive.conflictRevAfter") }}
        </p>
        <div class="flex gap-2 mt-2">
          <el-button size="small" @click="store.adoptServerConflict()">{{ t("settings.drive.loadServerCopy") }}</el-button>
          <el-button size="small" text @click="store.conflict = null">{{ t("settings.drive.dismiss") }}</el-button>
        </div>
      </div>

      <!-- Dismissing the banner does not resolve the conflict: the draft is
           still stale against disk and Save stays disabled until reload/adopt
           (R1-36). This persistent note explains why. -->
      <div v-else-if="store.staleConflict" class="kt-v2-card p-3 !border-amber/50">
        <div class="kt-text-caption text-amber-shadow dark:text-amber-light flex items-start gap-1">
          <span class="i-carbon-warning mt-0.5 shrink-0" />
          <span>{{ t("settings.drive.staleConflictNote") }}</span>
        </div>
      </div>

      <div v-if="store.saveDurability === 'file_only'" class="kt-v2-card p-3 !border-amber/50">
        <div class="kt-text-caption text-amber-shadow dark:text-amber-light flex items-start gap-1">
          <span class="i-carbon-warning mt-0.5 shrink-0" />
          <span>{{ t("settings.drive.fileOnlyDurability") }}</span>
        </div>
      </div>

      <!-- Runtime enable + summary -->
      <div class="kt-v2-card p-4 flex flex-col gap-3">
        <div class="flex items-center justify-between">
          <div>
            <div class="font-medium text-warm-700 dark:text-warm-300 kt-text-body">{{ t("settings.drive.runtimeTitle") }}</div>
            <div class="kt-text-caption text-warm-500">
              {{ store.runtimeEnabled ? t("settings.drive.runtimeEnabled") : t("settings.drive.runtimeDisabled") }}
            </div>
          </div>
          <el-switch :model-value="store.runtimeEnabled" @change="store.setRuntimeEnabled($event)" />
        </div>

        <!-- Running snapshot (saved != running) -->
        <div v-if="store.runtimeStatus" class="kt-text-caption text-warm-500 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-warm-100 dark:border-warm-800 pt-2">
          <span>
            {{ t("settings.drive.running") }}
            <span :class="store.runtimeStatus.enabled ? 'text-aquamarine-shadow dark:text-aquamarine-light' : 'text-warm-500'">
              {{ store.runtimeStatus.enabled ? t("settings.drive.on") : t("settings.drive.off") }}
            </span>
          </span>
          <span v-if="store.runtimeStatus.durability"
            >{{ t("settings.drive.durability") }} <span class="font-mono">{{ store.runtimeStatus.durability }}</span></span
          >
          <span v-if="runningCounts">{{ t("settings.drive.records") }} {{ runningCounts }}</span>
          <span v-if="store.runtimeStatus.running_revision" class="font-mono">rev {{ shortRev(store.runtimeStatus.running_revision) }}</span>
        </div>
      </div>

      <!-- Runtime tuning (only meaningful when enabled) -->
      <el-collapse v-if="store.runtimeEnabled" class="tuning kt-v2-card overflow-hidden">
        <el-collapse-item :title="t('settings.drive.section.limits')" name="limits">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <NumberField v-model="store.draft.runtime.dispatcher_concurrency" :label="t('settings.drive.field.dispatcherConcurrency')" :min="1" />
            <NumberField v-model="store.draft.runtime.max_active_per_creature" :label="t('settings.drive.field.maxActivePerCreature')" :min="1" />
            <NumberField v-model="store.draft.runtime.max_pending_per_graph" :label="t('settings.drive.field.maxPendingPerGraph')" :min="1" />
            <NumberField v-model="store.draft.runtime.max_consecutive_drive_turns" :label="t('settings.drive.field.maxConsecutiveDriveTurns')" :min="1" />
          </div>
        </el-collapse-item>
        <el-collapse-item :title="t('settings.drive.section.retry')" name="retry">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <NumberField v-model="store.draft.runtime.retry.max_attempts" :label="t('settings.drive.field.maxAttempts')" :min="1" />
            <NumberField v-model="store.draft.runtime.retry.initial_backoff_s" :label="t('settings.drive.field.initialBackoff')" :min="0" :step="0.5" />
            <NumberField v-model="store.draft.runtime.retry.max_backoff_s" :label="t('settings.drive.field.maxBackoff')" :min="0" :step="1" />
            <NumberField v-model="store.draft.runtime.retry.jitter" :label="t('settings.drive.field.jitter')" :min="0" :max="1" :step="0.05" />
          </div>
        </el-collapse-item>
        <el-collapse-item :title="t('settings.drive.section.retention')" name="retention">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <NumberField v-model="store.draft.runtime.retention.terminal_days" :label="t('settings.drive.field.terminalDays')" :min="0" />
            <NumberField v-model="store.draft.runtime.retention.dead_letter_days" :label="t('settings.drive.field.deadLetterDays')" :min="0" />
            <NumberField v-model="store.draft.runtime.retention.acknowledged_delivery_days" :label="t('settings.drive.field.ackedDeliveryDays')" :min="0" />
            <NumberField v-model="store.draft.runtime.retention.superseded_delivery_days" :label="t('settings.drive.field.supersededDeliveryDays')" :min="0" />
            <NumberField v-model="store.draft.runtime.retention.progress_max_count" :label="t('settings.drive.field.progressMaxCount')" :min="1" />
            <NumberField v-model="store.draft.runtime.retention.progress_max_age_days" :label="t('settings.drive.field.progressMaxAgeDays')" :min="0" />
          </div>
        </el-collapse-item>
        <el-collapse-item :title="t('settings.drive.section.budgets')" name="budgets">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <NumberField v-model="store.draft.runtime.spec_max_bytes" :label="t('settings.drive.field.specMaxBytes')" :min="1" :step="1024" />
            <NumberField v-model="store.draft.runtime.presentation_max_bytes" :label="t('settings.drive.field.presentationMaxBytes')" :min="1" :step="1024" />
            <NumberField v-model="store.draft.runtime.metadata_max_bytes" :label="t('settings.drive.field.metadataMaxBytes')" :min="1" :step="1024" />
            <NumberField v-model="store.draft.runtime.evidence_max_bytes" :label="t('settings.drive.field.evidenceMaxBytes')" :min="1" :step="1024" />
          </div>
        </el-collapse-item>
      </el-collapse>

      <!-- Registrations -->
      <div class="flex flex-col gap-2">
        <div class="flex items-center justify-between">
          <div class="font-medium text-warm-700 dark:text-warm-300 kt-text-body">
            {{ t("settings.drive.registrationsTitle") }}
            <span class="kt-text-caption text-warm-500 font-normal"> {{ t("settings.drive.registrationsCount", { enabled: store.enabledCount, available: store.registrationView.length }) }} </span>
          </div>
        </div>
        <div v-if="store.registrationView.length === 0" class="kt-text-caption text-warm-500 italic py-3 text-center">{{ t("settings.drive.noRegistrations") }}</div>
        <DriveRegistrationCard v-for="reg in store.registrationView" :key="reg.name" :reg="reg" :disabled="store.saving || store.applying" @toggle="store.toggleRegistration" @update-wake="store.setRegistrationWake" @update-option="store.setRegistrationOption" @set-options="onSetOptions" />
        <div v-if="store.runtimeEnabled && store.enabledCount === 0" class="kt-text-caption text-amber-shadow dark:text-amber-light flex items-center gap-1"><span class="i-carbon-warning" /> {{ t("settings.drive.noEnabledRegistration") }}</div>
      </div>

      <!-- Active-record warning for pending disables -->
      <div v-if="store.pendingDisables.length" class="kt-v2-card p-3 !border-amber/50">
        <div class="kt-text-caption text-amber-shadow dark:text-amber-light flex items-start gap-1">
          <span class="i-carbon-warning mt-0.5 shrink-0" />
          <span>
            {{ t("settings.drive.pendingDisableBefore") }} <span class="font-mono">{{ store.pendingDisables.join(", ") }}</span> {{ t("settings.drive.pendingDisableMiddle") }}
            <button type="button" class="underline hover:text-iolite" @click="$emit('open-drives')">{{ t("settings.drive.drivesPanelLink") }}</button>
            {{ t("settings.drive.pendingDisableAfter") }}
          </span>
        </div>
      </div>

      <!-- Validation error -->
      <div v-if="store.validationError" class="kt-v2-card p-3 !border-coral/50">
        <div class="kt-text-caption text-coral-shadow dark:text-coral-light flex items-start gap-1">
          <span class="i-carbon-error mt-0.5 shrink-0" />
          <span>{{ store.validationError }}</span>
        </div>
      </div>

      <!-- Apply result (explicit applied_live / restart_required / rejected) -->
      <div v-if="store.applyResult" class="kt-v2-card p-3" :class="applyBorder">
        <div class="flex items-center gap-2 kt-text-body font-medium" :class="applyText">
          <span :class="applyIcon" />
          {{ applyLabel }}
        </div>
        <div v-if="applyRevs" class="kt-text-caption text-warm-500 mt-1 font-mono">{{ applyRevs }}</div>
        <ul v-if="store.applyResult.warnings?.length" class="kt-text-caption text-warm-500 mt-1 list-disc list-inside">
          <li v-for="(w, i) in store.applyResult.warnings" :key="i">{{ w }}</li>
        </ul>
      </div>

      <!-- Footer actions -->
      <div class="kt-v2-card flex flex-wrap items-center justify-end gap-2 sticky bottom-0 px-3 py-2" data-test="drive-settings-actions">
        <span v-if="store.dirty" class="kt-text-caption text-amber-shadow dark:text-amber-light flex items-center gap-1"> <span class="w-1.5 h-1.5 rounded-full bg-amber" /> {{ t("settings.drive.unsavedChanges") }} </span>
        <span v-else class="kt-text-caption text-warm-500">
          {{ t("settings.drive.saved") }} <span class="font-mono">rev {{ shortRev(store.savedRevision) }}</span>
        </span>
        <span class="flex-1" />
        <div class="flex flex-wrap justify-end gap-2 [&>.el-button]:!ml-0 max-md:[&>.el-button]:!px-2.5">
          <el-button size="small" :disabled="!store.dirty || store.validating" :loading="store.validating" @click="onValidate">{{ t("settings.drive.validate") }}</el-button>
          <el-button size="small" :disabled="!store.dirty" text @click="store.reset()">{{ t("settings.drive.discard") }}</el-button>
          <el-button size="small" type="primary" :disabled="!store.canSave || store.saving" :loading="store.saving" @click="onSave">{{ t("settings.drive.save") }}</el-button>
          <el-button size="small" type="success" plain :disabled="store.applying" :loading="store.applying" :title="store.dirty ? t('settings.drive.saveFirstTitle') : ''" @click="onApply">{{ t("settings.drive.apply") }}</el-button>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted } from "vue"
import { ElMessage } from "element-plus"

import DriveRegistrationCard from "@/features/drives/settings/DriveRegistrationCard.vue"
import NumberField from "@/features/drives/settings/DriveNumberField.vue"
import SitePicker from "@/features/cluster/SitePicker.vue"
import { useDriveSettingsStore } from "@/features/drives/store/driveSettings"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

defineEmits(["open-drives"])

const store = useDriveSettingsStore()
const { t } = useI18n()

const conflictMessage = computed(() => {
  const msg = store.conflict?.message
  if (msg === "Settings changed on disk since you loaded them. Compare and retry.") return t("settings.drive.conflictChanged")
  if (msg === "Settings changed on disk. Reload to see the current values.") return t("settings.drive.conflictReload")
  return msg || t("settings.drive.conflictChanged")
})

onMounted(() => {
  if (!store.draft && !store.loading) store.load()
})

// What the user has typed and not saved stays.
useServerChanged(["settings"], () => store.dirty || store.loading || store.load())

function onNodeChange(node) {
  store.setNode(node)
}

function shortRev(rev) {
  if (!rev) return "—"
  return String(rev).slice(0, 8)
}

const runningCounts = computed(() => {
  const counts = store.runtimeStatus?.counts || {}
  const parts = Object.entries(counts)
    .filter(([, n]) => n > 0)
    .map(([status, n]) => `${n} ${status}`)
  return parts.length ? parts.join(", ") : ""
})

function onSetOptions(name, options) {
  if (!store.draft) return
  const regs = store.draft.registrations
  const current = regs[name] || { enabled: false, options: {} }
  regs[name] = { ...current, options }
}

async function onValidate() {
  const res = await store.validate()
  if (res.ok) ElMessage.success(t("settings.drive.toast.valid"))
}

async function onSave() {
  const res = await store.save()
  if (res.ok) ElMessage.success(t("settings.drive.toast.saved"))
  else if (res.conflict) ElMessage.warning(t("settings.drive.toast.conflict"))
  else if (res.detail) ElMessage.error(res.detail)
}

async function onApply() {
  if (store.dirty) {
    ElMessage.warning(t("settings.drive.toast.saveFirst"))
    return
  }
  const res = await store.apply()
  if (res.result === "applied_live") ElMessage.success(t("settings.drive.toast.appliedLive"))
  else if (res.result === "restart_required") ElMessage.info(t("settings.drive.toast.restartRequired"))
  else ElMessage.error(t("settings.drive.toast.applyRejected"))
}

const applyLabel = computed(() => {
  switch (store.applyResult?.result) {
    case "applied_live":
      return t("settings.drive.applyResult.appliedLive")
    case "restart_required":
      return t("settings.drive.applyResult.restartRequired")
    default:
      return t("settings.drive.applyResult.rejected")
  }
})
const applyBorder = computed(() => {
  switch (store.applyResult?.result) {
    case "applied_live":
      return "!border-aquamarine/50"
    case "restart_required":
      return "!border-amber/50"
    default:
      return "!border-coral/50"
  }
})
const applyText = computed(() => {
  switch (store.applyResult?.result) {
    case "applied_live":
      return "text-aquamarine-shadow dark:text-aquamarine-light"
    case "restart_required":
      return "text-amber-shadow dark:text-amber-light"
    default:
      return "text-coral-shadow dark:text-coral-light"
  }
})
const applyIcon = computed(() => {
  switch (store.applyResult?.result) {
    case "applied_live":
      return "i-carbon-checkmark-filled"
    case "restart_required":
      return "i-carbon-restart"
    default:
      return "i-carbon-error"
  }
})
const applyRevs = computed(() => {
  const r = store.applyResult
  if (!r) return ""
  const parts = []
  if (r.desired_revision) parts.push(`desired ${shortRev(r.desired_revision)}`)
  if (r.running_revision) parts.push(`running ${shortRev(r.running_revision)}`)
  return parts.join(" · ")
})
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
  padding-inline: 1rem;
}

.tuning :deep(.el-collapse-item__content) {
  padding-inline: 1rem;
  padding-bottom: 0.75rem;
}
</style>
