<template>
  <SettingsGroup v-if="rows.length" :title="t('settings.outage.title')" :description="t('settings.outage.hint')" data-place="service-outage" data-provider-section="outage">
    <div v-for="row in rows" :key="row.name" class="px-4 py-3 flex flex-wrap items-center gap-x-5 gap-y-2" :data-test="`outage-${row.name}`">
      <label class="flex items-center gap-3 flex-1 min-w-48">
        <el-switch :model-value="row.outage.enabled" size="small" :aria-label="`${row.name}: ${t('settings.outage.on')}`" @update:model-value="save(row, { enabled: $event })" />
        <span class="min-w-0 truncate kt-text-body text-warm-800 dark:text-warm-100" :title="row.name">{{ row.name }}</span>
      </label>
      <div v-if="row.outage.enabled" class="flex flex-wrap items-center gap-x-5 gap-y-2 kt-text-caption text-warm-500">
        <label class="flex items-center gap-2" :title="t('settings.outage.endless')">
          <span>{{ t("settings.outage.tries") }}</span>
          <NumberInput :model-value="row.outage.tries" class="!w-24" size="small" controls-position="right" :min="0" :max="MOST_TRIES" :step="1" step-strictly :value-on-clear="USUAL_TRIES" :aria-label="`${row.name}: ${t('settings.outage.tries')}`" @change="save(row, { tries: $event })" />
        </label>
        <label class="flex items-center gap-2">
          <span>{{ t("settings.outage.first") }}</span>
          <NumberInput :model-value="row.outage.first_wait" class="!w-24" size="small" controls-position="right" :min="1" :max="LONGEST_FIRST" :value-on-clear="USUAL_FIRST" :aria-label="`${row.name}: ${t('settings.outage.first')}`" @change="save(row, { first_wait: $event })" />
        </label>
      </div>
    </div>
    <p class="px-4 py-3 kt-text-caption text-warm-500">{{ t("settings.outage.tries") }} {{ t("settings.outage.endless") }}</p>
  </SettingsGroup>
</template>

<script setup>
import { computed } from "vue"
import { ElMessage } from "element-plus"

import NumberInput from "@/design/form/NumberInput.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import { settingsAPI } from "@/platform/api/api"
import { withOutage } from "@/features/settings/providers/outage"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** For each provider in use: whether a creature waits while its service does not answer, how often it asks and how soon. Emits `saved` after a change. */
const props = defineProps({ backends: { type: Array, required: true } })
const emit = defineEmits(["saved"])

// The defaults and bounds of `llm/recovery/outage.py`.
const USUAL_TRIES = 20
const USUAL_FIRST = 30
const MOST_TRIES = 10_000
const LONGEST_FIRST = 24 * 3600

const { t } = useI18n()
const rows = computed(() => withOutage(props.backends))

async function save(row, fields) {
  try {
    await settingsAPI.saveOutage(row.name, fields)
    ElMessage.success(t("settings.outage.saved"))
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
  emit("saved")
}
</script>
