<template>
  <StatusSection id="jobs" :title="t('status.jobs')" icon="i-carbon-in-progress" :count="Object.keys(chat.runningJobs || {}).length" :empty="!rows.length && !programs.length" :loading="rosterPending(ctx.instance.value)" :empty-label="t('status.none.jobs')" v-bind="still.on">
    <div v-if="isCompact">
      <div v-for="row in rows" :key="row.id" class="kt-v2-line min-h-14 flex items-center gap-3 pl-4 pr-2 py-2 border-b last:border-b-0" :data-test="`status-job-${row.id}`">
        <span class="i-carbon-circle-dash shrink-0" :class="row.ended ? 'text-warm-500' : 'animate-spin text-aquamarine'" />
        <span class="flex-1 min-w-0">
          <span class="block truncate kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ row.name }}</span>
          <span class="block truncate kt-text-caption text-warm-500">{{ row.type }} · {{ row.tab ? tabLabel(row.tab, chat._rootSourceName) : "—" }} · {{ elapsed(row) }}</span>
          <WaitingLine :job-id="row.id" :still="still.held.value" />
        </span>
        <StopOne :row="row" class="kt-v2-b h-10 px-3 rounded-lg border kt-text-body" @stop="still.guard(() => stopJob(row))" />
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
            <span class="inline-flex items-center gap-1.5 font-medium text-warm-800 dark:text-warm-100"><span class="i-carbon-circle-dash" :class="row.ended ? 'text-warm-500' : 'animate-spin text-aquamarine'" />{{ row.name }}</span>
            <WaitingLine :job-id="row.id" :still="still.held.value" class="mt-0.5" />
          </td>
          <td class="kt-text-caption px-2 py-1.5 text-warm-500">{{ row.type }}</td>
          <td class="px-2 py-1.5 max-w-40 truncate text-warm-600 dark:text-warm-300">{{ row.tab ? tabLabel(row.tab, chat._rootSourceName) : "—" }}</td>
          <td class="kt-text-caption px-2 py-1.5 text-right font-mono text-warm-500">{{ elapsed(row) }}</td>
          <td class="px-4 py-1.5 text-right">
            <StopOne :row="row" class="kt-v2-b px-2 py-0.5 rounded border" @stop="still.guard(() => stopJob(row))" />
          </td>
        </tr>
      </tbody>
    </table>
    <LeftRunning :left="left" :rows="programs" :still="still" />
    <div v-if="error" class="px-4 py-2 kt-text-caption text-coral" role="alert">{{ error }}</div>
  </StatusSection>
</template>

<script setup>
import WaitingLine from "@/features/chat/tools/WaitingLine.vue"
import { tabLabel } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { rosterPending } from "@/state/sessions/members/creatures"
import { jobRows } from "@/features/session/model/status/statusModel"
import { useLeftRunning } from "@/features/session/model/status/useLeftRunning"
import { useStandStill } from "@/features/session/model/status/useStandStill"
import LeftRunning from "@/features/session/status/LeftRunning.vue"
import { useStopJob } from "@/features/session/model/status/useStopJob"
import { useV2T } from "@/platform/i18n/sessionTexts"
import StatusSection from "@/features/session/status/StatusSection.vue"
import StopOne from "@/features/session/status/StopOne.vue"
import { useDensity } from "@/platform/device/useDensity"
import { elapsedLabel } from "@/platform/time/elapsedLabel"

/** Running tools and sub-agents with elapsed time; stop one. Phones get one row per job. Below them what ended commands left running. In use, nothing in it moves. */
const ctx = useSessionV2()
const t = useV2T()
const { isCompact } = useDensity()
const chat = ctx.chat
const { error, stop: stopJob } = useStopJob(ctx, (job, reason) => t("status.stopFailed", { name: job.name, error: reason }))

const left = useLeftRunning(ctx)

const still = useStandStill()
const programs = still.keep(() => left.rows.value)
const rows = still.keep(() => jobRows(chat.runningJobs), { free: () => !programs.value.length })
const elapsed = (row) => (row.ended ? elapsedLabel(row.startedAt, row.endedAt) : chat.getJobElapsed(chat.runningJobs[row.id])) || "—"
</script>
