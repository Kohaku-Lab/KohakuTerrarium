<template>
  <AppSheet :title="t('history.filter')" test-id="history-filter-sheet" @close="$emit('close')">
    <h3 id="history-order" :class="CAPTION">{{ t("history.order") }}</h3>
    <div class="kt-v2-edge mx-4 mb-2.5 flex rounded-xl border overflow-hidden" role="radiogroup" aria-labelledby="history-order">
      <button v-for="o in SORTS" :key="o.value" type="button" role="radio" :aria-checked="sort === o.value" class="flex-1 min-h-[42px] px-2 text-[14.5px]" :class="sort === o.value ? 'bg-iolite text-white' : 'text-warm-700 dark:text-warm-200'" :data-test="`history-sort-${o.value}`" @click="sort = o.value">{{ t(o.label) }}</button>
    </div>

    <h3 id="history-projects" :class="CAPTION">{{ t("lab.history.project") }}</h3>
    <div role="radiogroup" aria-labelledby="history-projects">
      <button v-for="p in choices" :key="p.id" type="button" role="radio" :aria-checked="project === p.id" :class="SHEET_ROW" :data-test="`history-project-${p.id || 'all'}`" @click="pick(p.id)">
        <span :class="[SHEET_ICON, p.icon]" />
        <span class="flex-1 min-w-0 truncate"
          >{{ p.name }}<span v-if="p.node" class="text-sm text-warm-600 dark:text-warm-400"> · {{ t("lab.rail.projects.onNode", { node: p.node }) }}</span></span
        >
        <span v-if="p.count != null" class="shrink-0 text-sm text-warm-600 dark:text-warm-400 tabular-nums">{{ p.count }}</span>
        <span v-if="project === p.id" class="i-carbon-checkmark shrink-0 text-lg text-iolite dark:text-iolite-light" />
      </button>
    </div>

    <template v-if="sites.length">
      <h3 id="history-machines" :class="CAPTION" class="kt-v2-line border-t">{{ t("lab.history.resumeOn") }}</h3>
      <div role="radiogroup" aria-labelledby="history-machines">
        <button v-for="m in machines" :key="m.id" type="button" role="radio" :aria-checked="resumeOn === m.id" :class="SHEET_ROW" :data-test="`history-resume-on-${m.id || 'last'}`" @click="resumeOn = m.id">
          <span :class="[SHEET_ICON, m.icon]" />
          <span class="flex-1 min-w-0 truncate">{{ m.name }}</span>
          <span v-if="resumeOn === m.id" class="i-carbon-checkmark shrink-0 text-lg text-iolite dark:text-iolite-light" />
        </button>
      </div>
    </template>

    <button type="button" role="switch" :aria-checked="grouped" :class="SHEET_ROW" data-test="history-group" @click="grouped = !grouped">
      <span :class="SHEET_ICON" class="i-carbon-list" />
      <span class="flex-1 min-w-0">{{ t("history.byProject") }}</span>
      <span class="shrink-0 text-sm text-warm-600 dark:text-warm-400">{{ t(grouped ? "history.on" : "history.off") }}</span>
    </button>
    <button type="button" :class="SHEET_ROW" data-test="history-refresh" @click="$emit('refresh')">
      <span :class="SHEET_ICON" class="i-carbon-renew" />
      <span class="flex-1 min-w-0">{{ t("lab.history.refresh") }}</span>
    </button>
  </AppSheet>
</template>

<script setup>
import { computed } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { CAPTION, SHEET_ICON, SHEET_ROW } from "@/features/history/list/touch/look"
import { SORTS } from "@/features/history/list/useSavedSessions"
import { NO_PROJECT } from "@/features/shell/store/projects"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * How the History list on a touch screen is put together: its order, one
 * project or all (choosing one closes the sheet), the machine to resume on when there are
 * several `sites`, and headings by project. Every choice counts at once.
 */
const props = defineProps({
  projects: { type: Array, required: true },
  unassigned: { type: Number, default: 0 },
  all: { type: Number, default: null },
  sites: { type: Array, default: () => [] },
})
const sort = defineModel("sort", { type: String, required: true })
const project = defineModel("project", { type: String, required: true })
const resumeOn = defineModel("resumeOn", { type: String, required: true })
const grouped = defineModel("grouped", { type: Boolean, required: true })
const emit = defineEmits(["close", "refresh"])

const { t } = useI18n()
const choices = computed(() => [{ id: "", name: t("lab.history.allProjects"), icon: "i-carbon-folders", count: props.all }, ...props.projects.map((p) => ({ ...p, icon: "i-carbon-folder" })), { id: NO_PROJECT, name: t("lab.history.noProject"), icon: "i-carbon-document-blank", count: props.unassigned }])
const machines = computed(() => [
  { id: "", name: t("lab.history.lastRan"), icon: "i-carbon-recently-viewed" },
  ...props.sites.map((site) => ({
    id: site.nodeId,
    name: site.isHost ? t("cluster.site.host") : site.nodeId,
    icon: "i-carbon-bare-metal-server",
  })),
])

function pick(id) {
  project.value = id
  emit("close")
}
</script>
