<template>
  <aside ref="panelEl" class="kt-v2-panel kt-v2-edge shrink-0 border-l flex flex-col min-h-0" :style="collapsed ? null : { width: `${width}px` }" :class="[collapsed ? 'w-12' : '', floating ? 'absolute inset-y-0 right-0 z-5 max-w-full shadow-lg' : 'relative']" data-test="lab-recent">
    <template v-if="collapsed">
      <div class="flex flex-col items-center gap-1 py-2 [@media(pointer:coarse)]:py-1">
        <button type="button" class="w-8 h-8 rounded-md flex items-center justify-center text-warm-500 hover:text-warm-800 dark:hover:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-700/50" :title="t('lab.recentPanel.expand')" data-test="lab-recent-collapse" @click="toggle"><span class="i-carbon-side-panel-open" /></button>
        <button type="button" class="w-8 h-8 rounded-md flex flex-col items-center justify-center text-warm-500 hover:text-iolite hover:bg-warm-200/60 dark:hover:bg-warm-700/50" :title="t('lab.recent')" @click="toggle">
          <span class="i-carbon-recently-viewed" /><span v-if="restedTotal" class="kt-text-micro font-mono leading-none mt-0.5">{{ restedTotal }}</span>
        </button>
      </div>
    </template>
    <template v-else>
      <header class="h-10 [@media(pointer:coarse)]:h-12 shrink-0 flex items-center gap-2 [@media(pointer:coarse)]:gap-0 pl-3.5 pr-1.5 [@media(pointer:coarse)]:pr-0.5">
        <h2 class="flex-1 flex items-center gap-1.5 kt-text-micro font-semibold uppercase tracking-wider text-warm-500">
          {{ t("lab.recent") }}<span v-if="restedTotal" class="font-mono font-normal tracking-normal text-warm-400" data-test="lab-recent-count">{{ restedTotal }}</span>
        </h2>
        <button type="button" class="kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="lab-recent-all" @click="recent.openHistory()">{{ t("lab.history.openAll") }}</button>
        <button type="button" class="w-7 h-7 rounded-md flex items-center justify-center text-warm-400 hover:text-warm-700 dark:hover:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-700/50" :title="t('lab.recentPanel.collapse')" data-test="lab-recent-collapse" @click="toggle"><span class="i-carbon-side-panel-close" /></button>
      </header>
      <div class="flex-1 min-h-0 overflow-y-auto">
        <div v-if="recent.error.value" class="kt-v2-line border-t px-3.5 py-3 kt-text-caption text-coral" role="alert">{{ recent.error.value }}</div>
        <div v-else-if="!recent.rows.value.length" class="kt-v2-line border-t px-3.5 py-3 kt-text-caption text-warm-500 tabular-nums [text-wrap:balance]">{{ recent.loading.value ? line : recent.away?.value ? t("marks.count", { n: recent.away.value }) : t("sessions.noSaved") }}</div>
        <div v-else-if="!rested.length" class="kt-v2-line border-t px-3.5 py-3 kt-text-caption text-warm-500 [text-wrap:balance]" data-test="lab-recent-running">{{ t("lab.recentPanel.allRunning") }}</div>
        <template v-else>
          <LabRecentRow v-for="r in rested" :key="r.key" :row="r" :open="openKey === r.key" :resuming="recent.resuming.value" @toggle="openKey = openKey === $event ? null : $event" @view="recent.view" @resume="recent.resume" />
        </template>
      </div>
      <footer v-if="recent.rows.value.length" class="kt-v2-edge shrink-0 border-t px-3.5 py-2 [@media(pointer:coarse)]:py-0.5"><LabStatsLine /></footer>
    </template>
    <div v-if="!collapsed" class="kt-v2-grip -left-[5px]" :class="{ 'is-dragging': dragging }" :title="t('shell.rail.resize')" :aria-label="t('grip.width', { name: t('lab.recent') })" :aria-description="t('grip.hint')" data-test="lab-recent-grip" v-bind="grip" />
  </aside>
</template>

<script setup>
import { computed, ref } from "vue"

import { useIndexReading } from "@/features/history/list/useIndexReading"
import LabRecentRow from "@/features/lab/desktop/LabRecentRow.vue"
import LabStatsLine from "@/features/lab/desktop/LabStatsLine.vue"
import { useResizableWidth } from "@/design/split/useResizableWidth"
import { useSidePanel } from "@/design/split/useSidePanel"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The lab's right panel: the latest saved sessions that do not run, one open at a time for
 * its details, All history, and the lab's numbers at the foot. Resizable by
 * its grip (double-click resets) or collapsed to an icon strip; both choices
 * are remembered. A lab of little width has the strip.
 */
const props = defineProps({ recent: { type: Object, required: true } })

/** In rem: the running sessions keep one tile of their smallest width beside it. */
const ROOM = 42
const { t } = useI18n()
const { width, dragging, grip } = useResizableWidth({ key: "kt.lab.recent.width", min: 240, max: 560, initial: 320, edge: "left" })
const panelEl = ref(null)
const { collapsed, floating, toggle } = useSidePanel({ key: "kt.lab.recent.collapsed", panel: panelEl, room: ROOM })
const openKey = ref(null)
// One that runs stands beside the panel.
const rested = computed(() => props.recent.rows.value.filter((row) => !row.live))
const restedTotal = computed(() => Math.max(0, props.recent.total.value - (props.recent.rows.value.length - rested.value.length)))
const { line } = useIndexReading(() => props.recent.loading.value)
</script>
