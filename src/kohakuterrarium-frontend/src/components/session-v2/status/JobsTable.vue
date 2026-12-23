<template>
  <StatusSection id="jobs" :title="t('status.jobs')" icon="i-carbon-in-progress" :count="rows.length" :empty="!rows.length" :empty-label="t('status.none.jobs')">
    <div v-if="error" class="px-4 py-2 text-xs text-coral" role="alert">{{ error }}</div>
    <div v-if="isCompact">
      <div v-for="row in rows" :key="row.id" class="kt-v2-line min-h-14 flex items-center gap-3 pl-4 pr-2 py-2 border-b last:border-b-0" :data-test="`status-job-${row.id}`">
        <span class="i-carbon-circle-dash animate-spin text-aquamarine shrink-0" />
        <span class="flex-1 min-w-0">
          <span class="block truncate text-sm font-medium text-warm-800 dark:text-warm-100">{{ row.name }}</span>
          <span class="block truncate text-xs text-warm-500"
            >{{ row.type }} · {{ row.tab ? tabLabel(row.tab, chat._rootSourceName) : "—" }} · {{ chat.getJobElapsed(chat.runningJobs[row.id]) || "—" }}<template v-if="row.waitingFor"> · {{ waitingText(row, say) }}</template></span
          >
        </span>
        <span v-if="row.cancelling" class="text-xs text-warm-500 shrink-0">{{ t("status.cancelling") }}</span>
        <button v-else type="button" class="kt-v2-b h-10 px-3 shrink-0 rounded-lg border border-coral/30 text-sm text-coral active:bg-coral/10" @click="stopJob(row)">{{ t("status.stop") }}</button>
      </div>
    </div>
    <table v-else class="w-full text-xs">
      <thead class="text-warm-500 text-left">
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
          <td class="px-4 py-2">
            <span class="inline-flex items-center gap-1.5 font-medium text-warm-800 dark:text-warm-100"><span class="i-carbon-circle-dash animate-spin text-aquamarine" />{{ row.name }}</span>
            <span v-if="row.waitingFor" class="block text-amber-shadow dark:text-amber-light" :data-test="`status-job-waiting-${row.id}`">{{ waitingText(row, say) }}</span>
          </td>
          <td class="px-2 py-2 text-warm-500">{{ row.type }}</td>
          <td class="px-2 py-2 text-warm-600 dark:text-warm-300">{{ row.tab ? tabLabel(row.tab, chat._rootSourceName) : "—" }}</td>
          <td class="px-2 py-2 text-right font-mono text-warm-500">{{ chat.getJobElapsed(chat.runningJobs[row.id]) || "—" }}</td>
          <td class="px-4 py-2 text-right">
            <span v-if="row.cancelling" class="text-warm-500">{{ t("status.cancelling") }}</span>
            <button v-else class="kt-v2-b px-2 py-0.5 rounded border border-coral/30 text-coral hover:bg-coral/10" @click="stopJob(row)">{{ t("status.stop") }}</button>
          </td>
        </tr>
      </tbody>
    </table>
  </StatusSection>
</template>

<script setup>
import { computed } from "vue"

import { tabLabel } from "@/components/session-v2/model/creatureKeys"
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import { jobRows } from "@/components/session-v2/model/status/statusModel"
import { useStopJob } from "@/components/session-v2/model/status/useStopJob"
import { useV2T } from "@/components/session-v2/model/v2Strings"
import StatusSection from "@/components/session-v2/status/StatusSection.vue"
import { useDensity } from "@/composables/useDensity"
import { useI18n } from "@/utils/i18n"
import { waitingText } from "@/utils/jobWaiting"

/** Running tools and sub-agents with elapsed time; stop one. Phones get one row per job. */
const ctx = useSessionV2()
const t = useV2T()
const { t: say } = useI18n()
const { isCompact } = useDensity()
const chat = ctx.chat
const { error, stop: stopJob } = useStopJob(ctx, (job, reason) => t("status.stopFailed", { name: job.name, error: reason }))

const rows = computed(() => jobRows(chat.runningJobs))
</script>
