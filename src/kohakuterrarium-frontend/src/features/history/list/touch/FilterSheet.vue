<template>
  <AppSheet :title="t('history.filter')" test-id="history-filter-sheet" @close="$emit('close')">
    <h3 id="history-order" :class="CAPTION">{{ t("history.order") }}</h3>
    <div class="kt-v2-edge mx-4 mb-2.5 flex rounded-xl border overflow-hidden" role="radiogroup" aria-labelledby="history-order">
      <button v-for="o in sorts" :key="o.value" type="button" role="radio" :aria-checked="sort === o.value" class="flex-1 min-h-[42px] px-2 text-[14.5px]" :class="sort === o.value ? 'bg-iolite text-white' : 'text-warm-700 dark:text-warm-200'" :data-test="`history-sort-${o.value}`" @click="sort = o.value">{{ t(o.label) }}</button>
    </div>

    <div class="mx-4 mb-1 flex gap-2.5">
      <label v-for="one in narrow" :key="one.id" class="flex-1 min-w-0 flex flex-col gap-1.5 text-[13px] font-semibold text-warm-600 dark:text-warm-400">
        {{ t(one.title) }}
        <select :value="one.value" class="kt-v2-edge kt-v2-card !rounded-xl w-full min-w-0 h-11 px-3 border text-[15px] font-normal text-warm-800 dark:text-warm-100" :data-test="`history-${one.id}`" @change="one.pick($event.target.value)">
          <option value="">{{ t(one.any) }}</option>
          <option v-for="o in one.options" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
      </label>
    </div>

    <h3 id="history-projects" :class="CAPTION">{{ t("lab.history.project") }}</h3>
    <ProjectRows :model-value="project" :projects="projects" :all="all" :none="{ count: unassigned }" aria-labelledby="history-projects" @update:model-value="pick" />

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
    <button v-if="away || showAway" type="button" role="switch" :aria-checked="showAway" :class="SHEET_ROW" data-control="history.hidden" data-test="history-show-hidden" @click="showAway = !showAway">
      <span :class="SHEET_ICON" class="i-carbon-archive" />
      <span class="flex-1 min-w-0">{{ t("marks.show") }}</span>
      <span class="shrink-0 text-sm text-warm-600 dark:text-warm-400">{{ showAway ? t("history.on") : away }}</span>
    </button>
    <button v-if="deleted.count" type="button" :class="SHEET_ROW" data-control="history.deleted" data-test="history-deleted" @click="$emit('deleted')">
      <span :class="SHEET_ICON" class="i-carbon-trash-can" />
      <span class="flex-1 min-w-0">{{ t("recentlyDeleted.title") }}</span>
      <span class="shrink-0 text-sm text-warm-600 dark:text-warm-400 tabular-nums">{{ deleted.count }}</span>
    </button>
    <button type="button" :class="SHEET_ROW" data-control="history.choose" data-test="history-choose" @click="$emit('choose')">
      <span :class="SHEET_ICON" class="i-carbon-checkbox-checked" />
      <span class="flex-1 min-w-0">{{ t("history.choose") }}</span>
    </button>
    <button type="button" :class="SHEET_ROW" data-test="history-import" @click="$emit('import')">
      <span :class="SHEET_ICON" class="i-carbon-document-import" />
      <span class="flex-1 min-w-0">{{ t("history.openFile") }}</span>
    </button>
    <button type="button" :class="SHEET_ROW" data-test="history-refresh" @click="$emit('refresh')">
      <span :class="SHEET_ICON" class="i-carbon-renew" />
      <span class="flex-1 min-w-0">{{ t("lab.history.refresh") }}</span>
    </button>
  </AppSheet>
</template>

<script setup>
import { computed, onMounted } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { CAPTION, SHEET_ICON, SHEET_ROW } from "@/features/phone/sheet/look"
import ProjectRows from "@/features/phone/sheet/ProjectRows.vue"
import { machineName } from "@/state/machines/machineName"
import { useRecentlyDeletedStore } from "@/state/sessions/saved/recentlyDeleted"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/deletionTexts"

/**
 * How the History list on a touch screen is put together: its order, a month, a creature,
 * one project or all (choosing one closes the sheet), the machine to resume on when there are
 * several `sites`, headings by project, the archived sessions (`away`) and those `deleted` lately when there are any. Every choice counts at once. `choose` starts to
 * choose several rows, `import` takes in a session file.
 */
const props = defineProps({
  sorts: { type: Array, required: true },
  months: { type: Array, default: () => [] },
  creatures: { type: Array, default: () => [] },
  projects: { type: Array, required: true },
  unassigned: { type: Number, default: 0 },
  all: { type: Number, default: null },
  sites: { type: Array, default: () => [] },
  away: { type: Number, default: 0 },
})
const sort = defineModel("sort", { type: String, required: true })
const project = defineModel("project", { type: String, required: true })
const resumeOn = defineModel("resumeOn", { type: String, required: true })
const grouped = defineModel("grouped", { type: Boolean, required: true })
const month = defineModel("month", { type: String, required: true })
const creature = defineModel("creature", { type: String, required: true })
const showAway = defineModel("showAway", { type: Boolean, default: false })
const emit = defineEmits(["close", "refresh", "choose", "import", "deleted"])

const { t } = useI18n()
const deleted = useRecentlyDeletedStore()
onMounted(deleted.load)
const machines = computed(() => [
  { id: "", name: t("lab.history.lastRan"), icon: "i-carbon-recently-viewed" },
  ...props.sites.map((site) => ({
    id: site.nodeId,
    name: machineName(site.nodeId, t),
    icon: "i-carbon-bare-metal-server",
  })),
])

const narrow = computed(() => [
  { id: "month", title: "history.month", any: "history.anyTime", value: month.value, options: props.months, pick: (value) => (month.value = value) },
  { id: "creature", title: "history.creature", any: "history.anyCreature", value: creature.value, options: props.creatures.map(({ name }) => ({ value: name, label: name })), pick: (value) => (creature.value = value) },
])

function pick(id) {
  project.value = id
  emit("close")
}
</script>
