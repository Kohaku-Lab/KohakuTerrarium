<template>
  <div ref="rootEl" class="h-full min-h-0 overflow-y-auto py-1" :style="{ maxHeight: height }" data-test="v2-widget-jobs" v-bind="still.on">
    <div v-if="!rows.length && !programs.length" class="px-3 py-6 text-center kt-text-caption text-warm-400">{{ t("widget.jobs.empty") }}</div>
    <div v-for="j in rows" :key="j.id" class="flex items-center gap-2.5 px-3 py-2 hover:bg-warm-200/60 dark:hover:bg-warm-800/60" :data-test="`widget-job-${j.id}`">
      <span class="shrink-0 w-6 flex justify-center" :class="{ 'opacity-50': j.ended }">
        <HelperMark :kind="helperKind(j)"><span class="kt-text-body" :class="j.type === 'subagent' ? 'i-carbon-bot text-taaffeite' : 'i-carbon-tool-kit text-sapphire dark:text-sapphire-light'" /></HelperMark>
      </span>
      <div class="min-w-0 flex-1">
        <div class="kt-text-body text-warm-800 dark:text-warm-100 truncate font-medium">{{ j.name }}</div>
        <div class="kt-text-caption text-warm-400 truncate">
          {{ j.type === "subagent" ? t("widget.jobs.subagent") : t("widget.jobs.tool") }}<template v-if="j.tab"> · {{ tabLabel(j.tab, ctx.chat._rootSourceName) }}</template> · <span class="font-mono">{{ elapsed(j) }}</span>
        </div>
        <WaitingLine :job-id="j.id" :still="still.held.value" class="mt-0.5" />
      </div>
      <button v-if="j.type === 'subagent'" class="h-6 px-2 rounded kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10 shrink-0" @click="view(j)">{{ t("widget.jobs.view") }}</button>
      <StopOne :row="j" class="h-6 px-2 rounded kt-text-body" @stop="still.guard(() => stop(j))" />
    </div>
    <LeftRunning :left="left" :rows="programs" :still="still" />
    <div v-if="error" class="kt-v2-chrome sticky bottom-0 px-3 py-1 kt-text-caption text-coral" role="alert">{{ error }}</div>
  </div>
</template>

<script setup>
import { ref, watch } from "vue"

import HelperMark from "@/features/looks/helpers/HelperMark.vue"
import { helperKind } from "@/features/looks/helpers/animals"
import WaitingLine from "@/features/chat/tools/WaitingLine.vue"
import { tabLabel } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { jobRows } from "@/features/session/model/status/statusModel"
import { useLeftRunning } from "@/features/session/model/status/useLeftRunning"
import { useStandStill } from "@/features/session/model/status/useStandStill"
import LeftRunning from "@/features/session/status/LeftRunning.vue"
import StopOne from "@/features/session/status/StopOne.vue"
import { useStopJob } from "@/features/session/model/status/useStopJob"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { elapsedLabel } from "@/platform/time/elapsedLabel"

/** Running tools and sub-agents of the session with elapsed time; stop one, or open a sub-agent beside the chat. Below them what ended commands left running. In use, nothing in it moves. */
defineProps({ mode: { type: String, default: "widget" } })

const ctx = useSessionV2()
const t = useV2T()
const { error, stop, ownerOf } = useStopJob(ctx)
const left = useLeftRunning(ctx)

const still = useStandStill()
const programs = still.keep(() => left.rows.value)
const rows = still.keep(() => jobRows(ctx.chat.runningJobs || {}), { free: () => !programs.value.length })

// The window is fixed at its bottom: with a new row it would grow upwards, and all rows with it.
const rootEl = ref(null)
const height = ref("")
watch(still.held, (held) => (height.value = held ? `${rootEl.value.offsetHeight}px` : ""), { flush: "sync" })

// `_jobTick` is the chat store's visibility-paused 1 s clock while jobs run.
function elapsed(j) {
  void ctx.chat._jobTick
  return elapsedLabel(j.startedAt, j.endedAt)
}

function view(j) {
  ctx.closeWidget()
  ctx.openSide("subagent", { parent: ownerOf(j), jobId: j.id, name: j.name, status: j.ended ? "done" : "running", live: true })
}
</script>
