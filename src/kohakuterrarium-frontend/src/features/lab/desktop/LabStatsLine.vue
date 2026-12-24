<template>
  <button type="button" class="w-full flex flex-wrap items-center gap-x-3 gap-y-1 kt-text-caption text-warm-500 text-left hover:text-warm-700 dark:hover:text-warm-300" :title="t('lab.stats.open')" data-test="lab-stats" @click="tabs.openTab({ kind: 'stats', id: 'stats' })">
    <span v-for="s in items" :key="s.id" class="flex items-center gap-1" :data-test="`lab-stat-${s.id}`">
      <span v-if="s.before">{{ s.before }}</span>
      <span class="font-mono text-warm-700 dark:text-warm-200">{{ s.value }}</span>
      <span v-if="s.after">{{ s.after }}</span>
    </span>
  </button>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import { useSessionDeleteStore } from "@/features/shell/store/sessionDelete"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { statsAPI } from "@/platform/api/api"
import { around } from "@/platform/i18n/around"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * How many sessions the list has and what is saved takes on the disk, in one quiet
 * line. The size is read once and again when a session is deleted in this window.
 * Opens the Stats page, which has all other numbers.
 */
const props = defineProps({ saved: { type: Number, required: true } })
const { t } = useI18n()
const tabs = useTabsStore()
const deletes = useSessionDeleteStore()
const disk = ref({})

function loadDisk() {
  statsAPI
    .diskUsage()
    .then((r) => (disk.value = r || {}))
    .catch(() => {})
}

function formatBytes(b) {
  if (!b) return "0 B"
  if (b < 1024 * 1024) return `${Math.round(b / 1024)} KB`
  if (b < 1024 ** 3) return `${(b / 1024 / 1024).toFixed(1)} MB`
  return `${(b / 1024 ** 3).toFixed(2)} GB`
}

const items = computed(() =>
  [
    { id: "saved", value: props.saved },
    { id: "disk", value: formatBytes(disk.value.total_bytes) },
  ].map((item) => ({ ...item, ...around(t, `lab.stats.${item.id}`, "n") })),
)

watch(
  () => deletes.completed,
  (gone) => {
    if (gone) loadDisk()
  },
)

onMounted(loadDisk)
</script>
