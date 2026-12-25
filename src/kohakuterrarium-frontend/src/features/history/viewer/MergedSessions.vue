<template>
  <div v-if="sessions.length" class="flex flex-col gap-0.5" data-test="merged-sessions">
    <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.tree.merged") }}</div>
    <button v-for="session in sessions" :key="session.id" type="button" class="text-left kt-text-body px-2 py-1 rounded border-0 bg-transparent hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-start gap-1.5 text-warm-700 dark:text-warm-300" :class="touch ? 'min-h-11 kt-text-body' : ''" :title="session.about || session.name" @click="open(session)">
      <span class="i-carbon-direction-merge shrink-0 mt-0.5 text-warm-400" />
      <span class="min-w-0 flex-1">
        <span class="flex items-baseline gap-1.5"
          ><span class="min-w-0 flex-1 truncate">{{ session.name }}</span
          ><span class="shrink-0 kt-text-caption text-warm-500 dark:text-warm-400">{{ session.when }}</span></span
        >
        <span v-if="session.about" class="block truncate kt-text-caption text-warm-500 dark:text-warm-400">{{ session.about }}</span>
      </span>
    </button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { historyRow, whenLabel } from "@/features/history/list/historyRows"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The sessions that were joined with this one, as each was before that; a click opens it. */
const { t } = useI18n()
const detail = useSessionDetailStore()
const tabs = useTabsStore()
const { isCompact: touch } = useDensity()

const sessions = computed(() =>
  (detail.tree?.nodes || [])
    .filter((node) => node.is_merged_stub)
    .map((node) => {
      const row = historyRow(node.row, t)
      const about = row.label === row.recipe ? row.line : row.label
      return { id: node.id, name: row.recipe, about, when: whenLabel(row.lastActive, t) }
    }),
)

function open({ id, name }) {
  tabs.openTab({ kind: "session-viewer", id: `session:${id}`, name: id, config_name: name })
}
</script>
