<template>
  <div class="flex flex-col gap-3" data-test="spawn-settings">
    <div>
      <div class="text-sm font-medium text-warm-800 dark:text-warm-100">{{ t("settings.spawn.title") }}</div>
      <div class="text-xs text-warm-500 mt-1">{{ t("settings.spawn.hint") }}</div>
    </div>
    <template v-if="limits">
      <SpawnRule :limits="limits" :labels="labels" :change="save" />
      <div v-if="series" class="text-xs text-warm-500" data-test="spawn-series">{{ t("settings.spawn.series", { list: series }) }}</div>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import SpawnRule from "@/features/graph/team/SpawnRule.vue"
import { settingsAPI } from "@/platform/api/api"
import { byGeneration } from "@/features/graph/model/data/spawn"
import { useI18n } from "@/platform/i18n/i18n"

/** The spawn limits of the whole KT, for every line whose topmost creature states none. */
const { t } = useI18n()
const limits = ref(null)
const labels = computed(() => ({ first: t("settings.spawn.first"), ratio: t("settings.spawn.ratio") }))
const series = computed(() => byGeneration(limits.value.first, limits.value.ratio).join(", "))

async function save(values) {
  try {
    limits.value = await settingsAPI.saveSpawn(values)
    ElMessage.success(t("settings.spawn.saved"))
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
  }
}

onMounted(async () => {
  try {
    limits.value = await settingsAPI.getSpawn()
  } catch {
    /* A server without the setting shows none. */
  }
})
</script>
