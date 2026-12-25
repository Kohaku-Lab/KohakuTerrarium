<template>
  <div class="kt-tap">
    <div class="flex items-center justify-between px-3 py-1">
      <span class="kt-text-micro uppercase tracking-wider text-warm-600 dark:text-warm-500 font-medium"> {{ t("lab.rail.running") }} </span>
      <span class="kt-text-caption text-warm-600 dark:text-warm-400">{{ rows.length }}</span>
    </div>
    <div class="flex flex-col gap-0.5">
      <RailItem v-for="conversation in rows" :key="conversation.id" :instance="conversation" />
      <div v-if="counting || rows.length === 0" class="px-3 py-2 kt-text-caption text-warm-600 dark:text-warm-400 italic tabular-nums">{{ counting ? line : t("lab.rail.runningEmpty") }}</div>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useIndexReading } from "@/features/history/list/useIndexReading"
import RailItem from "@/features/shell/rail/RailItem.vue"
import { useShownMarks } from "@/features/shell/rail/useShownMarks"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useI18n } from "@/platform/i18n/i18n"

/** The sessions that run, and in their place those that wait for their machine and that the user did not put away. */

const conversations = useConversationsStore()
const cluster = useClusterStore()
const marks = useShownMarks()
const { t } = useI18n()
const { counting, line } = useIndexReading(() => !conversations.asked && conversations.loading)
const rows = computed(() => conversations.ownRows.filter((row) => row.is_live || (cluster.waitsFor(row) && (marks.value.showHidden || !marks.value.isHidden(row.saved_name)))))
</script>
