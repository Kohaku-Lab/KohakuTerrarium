<template>
  <div class="h-full min-h-0 overflow-y-auto py-1" data-test="v2-widget-jobs">
    <div v-if="error" class="px-3 py-1 kt-text-caption text-coral">{{ error }}</div>
    <div v-if="!rows.length && !left.rows.value.length" class="px-3 py-6 text-center kt-text-caption text-warm-400">{{ t("widget.jobs.empty") }}</div>
    <div v-for="j in rows" :key="j.id" class="flex items-center gap-2.5 px-3 py-2 hover:bg-warm-200/60 dark:hover:bg-warm-800/60">
      <span class="shrink-0 w-6 flex justify-center">
        <HelperMark :kind="helperKind(j)"><span class="kt-text-body" :class="j.type === 'subagent' ? 'i-carbon-bot text-taaffeite' : 'i-carbon-tool-kit text-sapphire dark:text-sapphire-light'" /></HelperMark>
      </span>
      <div class="min-w-0 flex-1">
        <div class="kt-text-body text-warm-800 dark:text-warm-100 truncate font-medium">{{ j.name }}</div>
        <div class="kt-text-caption text-warm-400 truncate">
          {{ j.type === "subagent" ? t("widget.jobs.subagent") : t("widget.jobs.tool") }}<template v-if="j.tab"> · {{ tabLabel(j.tab, ctx.chat._rootSourceName) }}</template> · <span class="font-mono">{{ elapsed(j) }}</span>
        </div>
        <WaitingLine :job-id="j.id" class="mt-0.5" />
      </div>
      <button v-if="j.type === 'subagent'" class="h-6 px-2 rounded kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10 shrink-0" @click="view(j)">{{ t("widget.jobs.view") }}</button>
      <span v-if="j.cancelling" class="kt-text-caption text-warm-400 shrink-0">{{ t("widget.jobs.cancelling") }}</span>
      <button v-else class="h-6 px-2 rounded kt-text-body text-coral hover:bg-coral/10 shrink-0" @click="stop(j)">{{ t("widget.stop") }}</button>
    </div>
    <LeftRunning :left="left" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import HelperMark from "@/features/looks/helpers/HelperMark.vue"
import { helperKind } from "@/features/looks/helpers/animals"
import WaitingLine from "@/features/chat/tools/WaitingLine.vue"
import { tabLabel } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { jobRows } from "@/features/session/model/status/statusModel"
import { useLeftRunning } from "@/features/session/model/status/useLeftRunning"
import LeftRunning from "@/features/session/status/LeftRunning.vue"
import { useStopJob } from "@/features/session/model/status/useStopJob"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { elapsedLabel } from "@/platform/time/elapsedLabel"

/** Running tools and sub-agents of the session with elapsed time; stop one, or open a sub-agent beside the chat. Below them what ended commands left running. */
defineProps({ mode: { type: String, default: "widget" } })

const ctx = useSessionV2()
const t = useV2T()
const { error, stop, ownerOf } = useStopJob(ctx)
const left = useLeftRunning(ctx)

const rows = computed(() => jobRows(ctx.chat.runningJobs || {}))

// `_jobTick` is the chat store's visibility-paused 1 s clock while jobs run.
function elapsed(j) {
  void ctx.chat._jobTick
  return elapsedLabel(j.startedAt)
}

function view(j) {
  ctx.closeWidget()
  ctx.openSide("subagent", { parent: ownerOf(j), jobId: j.id, name: j.name, status: "running", live: true })
}
</script>
