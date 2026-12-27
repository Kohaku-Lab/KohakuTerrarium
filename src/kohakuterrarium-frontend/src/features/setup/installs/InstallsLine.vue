<template>
  <div v-if="told.length" class="kt-v2-card !rounded-lg shrink-0 w-full pl-3 pr-1.5 py-1.5 flex items-center gap-x-2 kt-text-body text-warm-700 dark:text-warm-200" data-test="installs-line">
    <span :class="told[0].state === 'installing' ? 'i-carbon-circle-dash animate-spin text-iolite' : told[0].state === 'failed' ? 'i-carbon-warning-alt text-coral' : 'i-carbon-user-avatar text-iolite'" class="shrink-0" aria-hidden="true" />
    <button type="button" class="flex-1 min-w-0 min-h-11 sm:min-h-7 px-0 border-none bg-transparent text-left hover:text-iolite" data-test="installs-line-go" @click="connectModel()">
      <span v-for="row in told" :key="row.id" class="block leading-5 py-0.5">{{ row.text }}</span>
    </button>
    <button type="button" class="w-11 h-11 sm:w-7 sm:h-7 shrink-0 flex items-center justify-center rounded-md border-none bg-transparent text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :aria-label="t('common.close')" data-test="installs-line-close" @click="close"><span class="i-carbon-close" /></button>
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed } from "vue"

import { useInstalls } from "@/state/setup/installs"
import { connectModel, loadSetup, setup, stepsOpen, unfinished } from "@/state/setup/state"
import { setupAPI } from "@/state/setup/setupApi"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** What is still being installed or left to do, on the start page once the first steps are over; it leads to its row, and can be put away. */
const { t } = useI18n()
const { rows } = useInstalls()
const told = computed(() => (unfinished(setup.view) || stepsOpen.value ? [] : rows.value.filter((row) => !row.hidden)))

async function close() {
  try {
    await Promise.all(told.value.map((row) => setupAPI.quiet(row.id)))
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
  await loadSetup()
}
</script>
