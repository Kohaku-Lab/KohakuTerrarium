<template>
  <div role="radiogroup">
    <button v-for="p in choices" :key="p.id" type="button" role="radio" :aria-checked="project === p.id" :class="SHEET_ROW" :data-test="`history-project-${p.id || 'all'}`" @click="project = p.id">
      <span :class="[SHEET_ICON, p.icon]" />
      <span class="flex-1 min-w-0 truncate"
        >{{ p.name }}<span v-if="p.node" class="text-sm text-warm-600 dark:text-warm-400"> · {{ t("lab.rail.projects.onNode", { node: machineName(p.node, t) }) }}</span></span
      >
      <span v-if="p.count != null" class="shrink-0 text-sm text-warm-600 dark:text-warm-400 tabular-nums">{{ p.count }}</span>
      <span v-if="project === p.id" class="i-carbon-checkmark shrink-0 text-lg text-iolite dark:text-iolite-light" />
    </button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { SHEET_ICON, SHEET_ROW } from "@/features/phone/sheet/look"
import { machineName } from "@/state/machines/machineName"
import { NO_PROJECT } from "@/state/sessions/projects/projects"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The rows of a sheet that filters by project: all of them, each of `projects`
 * (`{id, name, node, count}`), and with `none` those without one (`{count}`).
 */
const props = defineProps({
  projects: { type: Array, required: true },
  all: { type: Number, default: null },
  none: { type: Object, default: null },
})
const project = defineModel({ type: String, required: true })

const { t } = useI18n()
const choices = computed(() => [{ id: "", name: t("lab.history.allProjects"), icon: "i-carbon-folders", count: props.all }, ...props.projects.map((p) => ({ ...p, icon: "i-carbon-folder" })), ...(props.none ? [{ ...props.none, id: NO_PROJECT, name: t("lab.history.noProject"), icon: "i-carbon-document-blank" }] : [])])
</script>
