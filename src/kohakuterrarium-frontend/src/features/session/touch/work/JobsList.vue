<template>
  <div class="overflow-y-auto overscroll-contain pb-4" data-test="jobs-list" v-bind="still.on">
    <template v-for="group in groups" :key="group.id">
      <h3 class="min-h-11 pt-2 flex items-center px-4 text-[13px] font-semibold text-warm-600 dark:text-warm-400">{{ t(`touch.jobs.${group.id}`) }} {{ group.count }}</h3>
      <p v-if="!group.jobs.length" class="px-4 py-3 text-sm text-warm-600 dark:text-warm-400">{{ t("touch.session.noJobs") }}</p>
      <button v-for="job in group.jobs" :key="job.id" type="button" class="kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 py-2 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`job-${job.id}`" @click="ctx.openSide('job', { id: job.id })">
        <JobMark :state="job.state" class="w-5 text-base" />
        <span class="flex-1 min-w-0">
          <span class="block truncate font-mono text-sm leading-5 text-warm-800 dark:text-warm-100"
            ><b class="font-semibold" :class="job.sub ? 'text-taaffeite-shadow dark:text-taaffeite-light' : 'text-iolite dark:text-iolite-light'">{{ job.sub ? `[${t("chat.call.sub")}] ${job.name}` : job.name }}</b> {{ jobLine(job.part) }}</span
          >
          <span class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">{{ [nameOf(job), noteOf(job)].filter(Boolean).join(" · ") }}</span>
        </span>
        <span class="shrink-0 font-mono text-[13px] text-warm-600 dark:text-warm-400">{{ timeOf(job) }}</span>
      </button>
    </template>
    <LeftRunning :left="left" :rows="programs" :still="still" />
    <p v-if="unread" class="px-4 pt-3 text-[13px] leading-[19px] text-warm-600 dark:text-warm-400" data-test="jobs-unread">{{ t("touch.jobs.unread") }}</p>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { creatureNameFor, tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useLeftRunning } from "@/features/session/model/status/useLeftRunning"
import { useStandStill } from "@/features/session/model/status/useStandStill"
import LeftRunning from "@/features/session/status/LeftRunning.vue"
import JobMark from "@/features/session/touch/work/JobMark.vue"
import { durationLabel, findJob, jobLine, jobList } from "@/features/session/touch/work/jobs"
import { useI18n } from "@/platform/i18n/i18n"
import { waitingText, waitsForAnswer } from "@/features/chat/tools/jobWaiting"
import { silenceOf, silenceText } from "@/features/chat/tools/silence"
import { elapsedLabel } from "@/platform/time/elapsedLabel"

/** What runs in the session and what finished, sub-agents included; a row opens the job. Below them what ended commands left running. Under a finger nothing in it moves. */
const ctx = useSessionV2()
const chat = ctx.chat
const { t } = useI18n()
const left = useLeftRunning(ctx)

const list = computed(() => jobList(chat))
const still = useStandStill()
const programs = still.keep(() => left.rows.value)
const finished = still.keep(() => list.value.finished, { gone: (job) => job, free: () => false })
const running = still.keep(() => list.value.running, { gone: (job) => findJob(chat, job.id) || { ...job, state: "done", cancelling: false, waitingFor: null }, free: () => !finished.value.length && !programs.value.length })
const groups = computed(() => [{ id: "running", jobs: running.value, count: list.value.running.length }, ...(finished.value.length ? [{ id: "finished", jobs: finished.value, count: list.value.finished.length }] : [])])
// Finished work is known only of conversations that were opened.
const unread = computed(() => (ctx.instance.value?.creatures || []).some((c) => !chat.messagesByTab?.[tabKeyFor(c.name, chat._rootSourceName)]))

const nameOf = (job) => (job.tab ? creatureNameFor(job.tab, chat._rootSourceName) : "")

function noteOf(job) {
  if (job.cancelling) return t("touch.jobs.stopping")
  if (job.waitingFor) return waitingText(job, t, waitsForAnswer(chat, job))
  if (job.state === "running") return (void chat._jobTick, silenceText(silenceOf(chat, job.tab, job.id), t))
  return job.state === "error" || job.state === "stopped" ? t(`touch.jobs.${job.state}`) : ""
}

function timeOf(job) {
  if (job.state !== "running") return durationLabel(job.duration)
  // `_jobTick` is the chat store's 1 s clock while jobs run.
  return (void chat._jobTick, elapsedLabel(job.startedAt))
}
</script>
