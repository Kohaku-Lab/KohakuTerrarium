<template>
  <StatusSection id="jobs" :title="t('status.jobs')" icon="i-carbon-in-progress" :count="rows.length" :empty="!rows.length && !left.rows.value.length" :loading="rosterPending(ctx.instance.value)" :empty-label="t('status.none.jobs')">
    <div v-if="error" class="px-4 py-2 kt-text-caption text-coral" role="alert">{{ error }}</div>
    <div v-if="isCompact">
      <div v-for="row in rows" :key="row.id" class="kt-v2-line min-h-14 flex items-center gap-3 pl-4 pr-2 py-2 border-b last:border-b-0" :data-test="`status-job-${row.id}`">
        <span class="i-carbon-circle-dash animate-spin text-aquamarine shrink-0" />
        <span class="flex-1 min-w-0">
          <span class="block truncate kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ row.name }}</span>
          <span class="block truncate kt-text-caption text-warm-500">{{ row.type }} · {{ row.tab ? tabLabel(row.tab, chat._rootSourceName) : "—" }} · {{ chat.getJobElapsed(chat.runningJobs[row.id]) || "—" }}</span>
          <WaitingLine :job-id="row.id" />
        </span>
        <span v-if="row.cancelling" class="kt-text-caption text-warm-500 shrink-0">{{ t("status.cancelling") }}</span>
        <button v-else type="button" class="kt-v2-b h-10 px-3 shrink-0 rounded-lg border border-coral/30 kt-text-body text-coral active:bg-coral/10" @click="stopJob(row)">{{ t("status.stop") }}</button>
      </div>
    </div>
    <table v-else-if="rows.length" class="w-full kt-text-body whitespace-nowrap">
      <thead class="kt-text-caption text-warm-500 text-left">
        <tr class="border-b kt-v2-line">
          <th class="font-medium px-4 py-2">{{ t("status.col.name") }}</th>
          <th class="font-medium px-2 py-2">{{ t("status.col.kind") }}</th>
          <th class="font-medium px-2 py-2">{{ t("status.col.creature") }}</th>
          <th class="font-medium px-2 py-2 text-right">{{ t("status.col.elapsed") }}</th>
          <th class="px-4 py-2" />
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.id" class="border-b last:border-b-0 kt-v2-line" :data-test="`status-job-${row.id}`">
          <td class="px-4 py-1.5 whitespace-normal">
            <span class="inline-flex items-center gap-1.5 font-medium text-warm-800 dark:text-warm-100"><span class="i-carbon-circle-dash animate-spin text-aquamarine" />{{ row.name }}</span>
            <WaitingLine :job-id="row.id" class="mt-0.5" />
          </td>
          <td class="kt-text-caption px-2 py-1.5 text-warm-500">{{ row.type }}</td>
          <td class="px-2 py-1.5 max-w-40 truncate text-warm-600 dark:text-warm-300">{{ row.tab ? tabLabel(row.tab, chat._rootSourceName) : "—" }}</td>
          <td class="kt-text-caption px-2 py-1.5 text-right font-mono text-warm-500">{{ chat.getJobElapsed(chat.runningJobs[row.id]) || "—" }}</td>
          <td class="px-4 py-1.5 text-right">
            <span v-if="row.cancelling" class="text-warm-500">{{ t("status.cancelling") }}</span>
            <button v-else class="kt-v2-b px-2 py-0.5 rounded border border-coral/30 text-coral hover:bg-coral/10" @click="stopJob(row)">{{ t("status.stop") }}</button>
          </td>
        </tr>
      </tbody>
    </table>
    <LeftRunning :left="left" />
  </StatusSection>
</template>

<script setup>
import { computed } from "vue"

import WaitingLine from "@/features/chat/tools/WaitingLine.vue"
import { tabLabel } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { rosterPending } from "@/state/sessions/members/creatures"
import { jobRows } from "@/features/session/model/status/statusModel"
import { useLeftRunning } from "@/features/session/model/status/useLeftRunning"
import LeftRunning from "@/features/session/status/LeftRunning.vue"
import { useStopJob } from "@/features/session/model/status/useStopJob"
import { useV2T } from "@/platform/i18n/sessionTexts"
import StatusSection from "@/features/session/status/StatusSection.vue"
import { useDensity } from "@/platform/device/useDensity"

/** Running tools and sub-agents with elapsed time; stop one. Phones get one row per job. Below them what ended commands left running. */
const ctx = useSessionV2()
const t = useV2T()
const { isCompact } = useDensity()
const chat = ctx.chat
const { error, stop: stopJob } = useStopJob(ctx, (job, reason) => t("status.stopFailed", { name: job.name, error: reason }))

const left = useLeftRunning(ctx)

const rows = computed(() => jobRows(chat.runningJobs))
</script>
