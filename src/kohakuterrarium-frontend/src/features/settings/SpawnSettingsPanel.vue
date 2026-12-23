<template>
  <SettingsGroup data-place="spawn" :title="t('settings.spawn.title')" :description="t('settings.spawn.hint')" data-test="spawn-settings">
    <div v-if="limits">
      <div :class="isCompact ? '' : 'px-4 pt-3 flex flex-col gap-3'"><SpawnRule :limits="limits" :labels="labels" :change="save" :touch="isCompact" /></div>
      <div v-if="series" class="px-4 py-3 kt-text-caption text-warm-500" data-test="spawn-series">{{ t("settings.spawn.series", { list: series }) }}</div>
    </div>
  </SettingsGroup>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SpawnRule from "@/features/graph/team/SpawnRule.vue"
import { settingsAPI } from "@/platform/api/api"
import { byGeneration } from "@/features/graph/model/data/spawn"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** The spawn limits of the whole KT, for every line whose topmost creature states none. */
const { t } = useI18n()
const { isCompact } = useDensity()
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

async function load() {
  try {
    limits.value = await settingsAPI.getSpawn()
  } catch {
    /* A server without the setting shows none. */
  }
}
onMounted(load)
useServerChanged(["settings"], load)
</script>
