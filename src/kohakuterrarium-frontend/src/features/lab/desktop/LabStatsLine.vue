<template>
  <button type="button" class="w-full flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-warm-500 text-left hover:text-warm-700 dark:hover:text-warm-300" :title="t('lab.stats.open')" data-test="lab-stats" @click="tabs.openTab({ kind: 'stats', id: 'stats' })">
    <span v-for="s in items" :key="s.id" class="flex items-center gap-1" :data-test="`lab-stat-${s.id}`">
      <span v-if="s.before">{{ s.before }}</span>
      <span class="font-mono" :class="s.tone || 'text-warm-700 dark:text-warm-200'">{{ s.value }}</span>
      <span v-if="s.after">{{ s.after }}</span>
    </span>
  </button>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { useSessionDeleteStore } from "@/features/shell/store/sessionDelete"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { statsAPI } from "@/platform/api/api"
import { around } from "@/platform/i18n/around"
import { useI18n } from "@/platform/i18n/i18n"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

/**
 * The lab's numbers in one quiet line: saved sessions, disk, and once something
 * ran in the last minutes how fast models answered and how much failed; opens
 * the Stats page. The saved count and disk size are read once, and again when a
 * session is deleted in this window.
 */
const METRICS_MS = 10000
const { t } = useI18n()
const tabs = useTabsStore()
const deletes = useSessionDeleteStore()
const disk = ref({})
const metrics = ref({})
let timer = null

function loadDisk() {
  statsAPI
    .diskUsage()
    .then((r) => (disk.value = r || {}))
    .catch(() => {})
}

async function loadMetrics() {
  try {
    metrics.value = await statsAPI.metrics()
    return true
  } catch {
    // Keep the last numbers and ask again.
    return false
  }
}

function formatBytes(b) {
  if (!b) return "0 B"
  if (b < 1024 * 1024) return `${Math.round(b / 1024)} KB`
  if (b < 1024 ** 3) return `${(b / 1024 / 1024).toFixed(1)} MB`
  return `${(b / 1024 ** 3).toFixed(2)} GB`
}

const p95 = computed(() => {
  let max = 0
  for (const win of Object.values(metrics.value?.histograms?.llm_response_ms || {})) max = Math.max(max, win?.["5m"]?.p95_ms || 0)
  return max
})
const errors = computed(() => (metrics.value?.rates?.error || []).reduce((a, b) => a + (Number(b) || 0), 0))
const ran = computed(() => p95.value > 0 || Object.values(metrics.value?.rates || {}).some((counts) => counts?.some(Number)))
const items = computed(() =>
  [
    { id: "saved", value: disk.value.count ?? "—" },
    { id: "disk", value: formatBytes(disk.value.total_bytes) },
    { id: "p95", value: seconds(p95.value), tone: p95.value > 5000 ? "text-coral" : p95.value > 1500 ? "text-amber" : "", absent: !p95.value },
    { id: "errors", value: errors.value, tone: errors.value ? "text-coral" : "", absent: !ran.value },
  ]
    .filter((item) => !item.absent)
    .map((item) => ({ ...item, ...around(t, `lab.stats.${item.id}`, "n") })),
)

const seconds = (ms) => (ms < 10000 ? (Math.ceil(ms / 100) / 10).toFixed(1) : Math.ceil(ms / 1000))

watch(
  () => deletes.completed,
  (gone) => {
    if (gone) loadDisk()
  },
)

onMounted(() => {
  loadDisk()
  loadMetrics()
  timer = createChangePoller("metrics", () => loadMetrics(), METRICS_MS)
  timer.start()
})
onBeforeUnmount(() => timer?.stop())
</script>
