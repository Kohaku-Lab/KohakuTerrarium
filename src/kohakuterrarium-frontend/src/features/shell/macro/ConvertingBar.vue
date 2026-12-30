<template>
  <div v-if="shown.length" ref="bar" class="kt-converting-bar fixed top-0 inset-x-0 z-40 px-4 py-2 border-b border-iolite/40 text-warm-800 dark:text-warm-100" data-test="converting">
    <div class="mx-auto max-w-5xl flex flex-col gap-1.5">
      <div v-for="row in shown" :key="row.name" class="flex flex-col gap-1" data-test="converting-row">
        <div class="flex items-baseline gap-3 kt-text-body">
          <span class="flex-1 min-w-0 font-medium break-words"><span class="i-carbon-renew animate-spin inline-block align-[-2px] mr-1.5 text-iolite dark:text-iolite-light" aria-hidden="true" />{{ row.label ? t("sessions.convertingTitle", { name: short(row.label) }) : t("sessions.convertingUnnamed") }}</span>
          <span class="shrink-0 tabular-nums" data-test="converting-far">{{ row.percent }}% · {{ clock(row) }}</span>
        </div>
        <div class="h-1 rounded-full overflow-hidden bg-warm-300 dark:bg-warm-700" role="progressbar" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="row.percent" :aria-label="t('sessions.resumePhase.converting')"><div class="h-full rounded-full bg-iolite-mark" :style="{ width: `${row.percent}%` }" /></div>
      </div>
      <p class="m-0 kt-text-body" role="status" data-test="converting-hint">{{ t("sessions.convertingHint") }}</p>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { useTopBar } from "@/design/dom/useTopBar"
import { useI18n } from "@/platform/i18n/i18n"
import { useConvertingStore } from "@/state/sessions/saved/converting"

/**
 * Over every page while a saved conversation is brought into the present format: how far that
 * is, how long it has taken, and that KT has to stay open.
 */
/** One that takes less than this is over before it could be read. */
const SHOWN_AFTER_MS = 500
const TICK_MS = 200
const NAME_CHARS = 32

const { t } = useI18n()
const converting = useConvertingStore()
const bar = ref(null)
useTopBar(bar)

const now = ref(Date.now())
let ticker = null
watch(
  () => converting.rows.length > 0,
  (any) => {
    clearInterval(ticker)
    now.value = Date.now()
    if (any) ticker = setInterval(() => (now.value = Date.now()), TICK_MS)
  },
  { immediate: true },
)
const shown = computed(() => converting.rows.filter((row) => now.value - row.since >= SHOWN_AFTER_MS))

const short = (name) => (name.length > NAME_CHARS ? `${name.slice(0, NAME_CHARS - 1)}…` : name)
function clock({ since }) {
  const seconds = Math.max(0, Math.floor((now.value - since) / 1000))
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
}

onMounted(converting.start)
onBeforeUnmount(() => {
  clearInterval(ticker)
  converting.stop()
})
</script>

<style scoped>
.kt-converting-bar {
  background: color-mix(in srgb, var(--kg-mark-iolite) 14%, var(--kg-card));
  padding-top: calc(0.5rem + env(safe-area-inset-top));
}
</style>
