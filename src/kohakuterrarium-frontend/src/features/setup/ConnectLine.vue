<template>
  <div v-if="open" class="kt-v2-card !rounded-lg shrink-0 w-full pl-3 pr-1.5 py-1.5 flex flex-wrap items-center gap-x-2 kt-text-body max-sm:kt-text-body text-warm-700 dark:text-warm-200" data-test="connect-line">
    <span class="flex-1 max-sm:basis-full max-sm:py-1.5">{{ t("setup.notConnected") }}</span>
    <button type="button" class="min-h-11 sm:min-h-7 px-3 rounded-md border-none font-medium bg-iolite text-white hover:bg-iolite-shadow" data-test="connect-line-go" @click="connectModel()">{{ t("setup.connect") }}</button>
    <button type="button" class="min-h-11 sm:min-h-7 px-2 rounded-md border-none bg-transparent text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" data-test="connect-line-later" @click="later">{{ t("setup.later") }}</button>
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed } from "vue"

import { connectModel, loadSetup, setup, unfinished, wasFine } from "@/features/setup/state"
import { setupAPI } from "@/features/setup/setupApi"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** The way to a model over a lab where something runs, as after the demo, until one is connected or put off. */
const { t } = useI18n()
const open = computed(() => unfinished(setup.view) && setup.view.audience === "owner" && !setup.view.connected)

async function later() {
  try {
    await setupAPI.dismiss()
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
    return
  }
  await loadSetup()
}

if (!setup.view && !wasFine()) loadSetup()
</script>
