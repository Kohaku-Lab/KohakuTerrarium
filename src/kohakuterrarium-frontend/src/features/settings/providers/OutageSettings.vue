<template>
  <section v-if="rows.length" class="kt-v2-card p-4 provider-section" data-place="service-outage" data-provider-section="outage">
    <h3 class="kt-text-body font-semibold text-warm-800 dark:text-warm-100">{{ t("settings.outage.title") }}</h3>
    <p class="mt-1.5 kt-text-caption leading-normal text-warm-500">{{ t("settings.outage.hint") }}</p>
    <div class="mt-2 divide-y divide-warm-100 dark:divide-warm-800">
      <div v-for="row in rows" :key="row.name" class="py-2.5 flex flex-wrap items-center gap-x-5 gap-y-2" :data-test="`outage-${row.name}`">
        <label class="flex items-center gap-3 flex-1 min-w-48">
          <el-switch :model-value="row.outage.enabled" size="small" :aria-label="`${row.name}: ${t('settings.outage.on')}`" @update:model-value="save(row, { enabled: $event })" />
          <span class="min-w-0 truncate kt-text-body text-warm-800 dark:text-warm-100" :title="row.name">{{ row.name }}</span>
        </label>
        <div v-if="row.outage.enabled" class="flex flex-wrap items-center gap-x-5 gap-y-2 kt-text-caption text-warm-500">
          <label class="flex items-center gap-2" :title="t('settings.outage.endless')">
            <span>{{ t("settings.outage.tries") }}</span>
            <el-input-number :model-value="row.outage.tries" class="!w-24" size="small" controls-position="right" :min="0" :max="MOST_TRIES" :step="1" step-strictly :value-on-clear="USUAL_TRIES" :aria-label="`${row.name}: ${t('settings.outage.tries')}`" @change="save(row, { tries: $event })" />
          </label>
          <label class="flex items-center gap-2">
            <span>{{ t("settings.outage.first") }}</span>
            <el-input-number :model-value="row.outage.first_wait" class="!w-24" size="small" controls-position="right" :min="1" :max="LONGEST_FIRST" :value-on-clear="USUAL_FIRST" :aria-label="`${row.name}: ${t('settings.outage.first')}`" @change="save(row, { first_wait: $event })" />
          </label>
        </div>
      </div>
    </div>
    <p class="mt-1 kt-text-caption text-warm-500">{{ t("settings.outage.tries") }} {{ t("settings.outage.endless") }}</p>
  </section>
</template>

<script setup>
import { computed } from "vue"
import { ElMessage } from "element-plus"

import { settingsAPI } from "@/platform/api/api"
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
// An older server does not say `outage`; an agent of another program waits by itself.
const rows = computed(() => props.backends.filter((one) => one.outage && one.available && !one.exclusive_to))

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
