<template>
  <div class="kt-v2-line border-t" :data-test="`lab-recent-${row.key}`">
    <div class="group relative flex items-start gap-1.5 pl-2 pr-3.5 py-2 [@media(pointer:coarse)]:py-3 cursor-pointer" :class="open ? 'bg-warm-200/40 dark:bg-warm-700/30' : 'hover:bg-warm-200/50 dark:hover:bg-warm-700/40'" @click="$emit('toggle', row.key)">
      <RowButton :aria-expanded="open" :aria-labelledby="wordsId" data-test="lab-recent-toggle" />
      <span class="shrink-0 w-4 h-[1.125rem] flex items-center justify-center text-warm-400" :class="open ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" />
      <div :id="wordsId" class="min-w-0 flex-1">
        <p class="m-0 kt-text-body leading-[1.125rem] text-warm-800 dark:text-warm-100 break-words" :class="open ? 'whitespace-pre-wrap' : 'line-clamp-2'" :title="open ? '' : row.label" data-test="lab-recent-headline">
          {{ row.label }}<span v-if="writtenBy && row.labelFrom === 'summary'" class="kt-text-caption text-warm-400"> · {{ writtenBy }}</span>
        </p>
        <p v-if="row.damage" class="m-0 kt-text-caption leading-4" :class="row.damage === 'unreadable' ? 'text-coral-shadow dark:text-coral-light' : 'text-amber-shadow dark:text-amber-light'" data-test="lab-recent-damage">{{ t(`history.damage.${row.damage}`) }}</p>
        <p v-else-if="under && !(open && under === row.asked)" class="m-0 kt-text-caption leading-4 text-warm-500" :class="open ? 'whitespace-pre-wrap break-words' : 'truncate'" data-test="lab-recent-asked">
          {{ under }}<span v-if="writtenBy" class="text-warm-400"> · {{ writtenBy }}</span>
        </p>
        <p v-if="resuming === row.key && resumeNote(t, resuming)" class="m-0 kt-text-caption leading-4 text-warm-500" role="status" data-test="lab-recent-note">{{ resumeNote(t, resuming) }}</p>
        <div v-if="chip || machine || row.keptFrom" class="mt-0.5 flex items-center gap-1.5 min-w-0">
          <span v-if="chip" class="shrink-0 kt-text-micro px-1.5 rounded flex items-center gap-1" :class="chip" :title="t(`lab.history.status.${row.status}Hint`)" :data-test="`lab-recent-status-${row.status}`"
            ><span class="shrink-0 w-1.5 h-1.5 rounded-full bg-current" /><span class="truncate max-w-40">{{ statusText(row, t) }}</span></span
          >
          <KeptFromChip v-if="row.keptFrom" :machine="row.keptFrom" />
          <span v-if="machine" class="shrink-0 kt-text-caption text-warm-500" data-test="lab-recent-machine">{{ machine }}</span>
        </div>
      </div>
      <span class="shrink-0 pt-0.5 kt-text-caption font-mono text-warm-400" :class="resuming === row.key ? 'hidden' : resumable && 'lab-recent-when'">{{ whenLabel(row.lastActive, t) }}</span>
      <button v-if="resumable" type="button" class="shrink-0 px-2 py-0.5 rounded border border-iolite/40 bg-iolite/10 kt-text-body text-iolite dark:text-iolite-light enabled:hover:bg-iolite enabled:hover:text-white" :class="resuming === row.key ? 'inline-flex' : ['lab-recent-go', resuming ? 'opacity-50' : '']" :disabled="!!resuming" data-test="lab-recent-resume" @click.stop="$emit('resume', row)">{{ resuming === row.key ? resumeLabel(t, resuming) : t(row.live ? "common.open" : "common.resume") }}</button>
    </div>
    <div v-if="open" class="pl-7 pr-3.5 pb-3 flex flex-col gap-2.5" data-test="lab-recent-detail">
      <HistoryQuote v-if="!row.damage" :session-key="row.key" :limit="3" :reload-key="row.lastActive" />
      <div class="flex items-center gap-1.5">
        <button type="button" class="kt-v2-edge kt-v2-card !rounded-lg h-7 px-2.5 border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center gap-1.5" data-test="lab-recent-view" @click="$emit('view', row)"><span class="i-carbon-view" />{{ t("lab.recentRow.viewHistory") }}</button>
        <button v-if="resumable" type="button" class="h-7 px-2.5 rounded-lg kt-text-body bg-iolite text-white enabled:hover:bg-iolite-shadow flex items-center gap-1.5" :class="resuming && resuming !== row.key ? 'opacity-50' : ''" :disabled="!!resuming" data-test="lab-recent-resume-detail" @click="$emit('resume', row)"><span :class="resuming === row.key ? 'i-carbon-renew animate-spin' : row.live ? 'i-carbon-chat' : 'i-carbon-play'" />{{ resuming === row.key ? resumeLabel(t, resuming) : t(row.live ? "common.open" : "common.resume") }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { resumeLabel, resumeNote } from "@/platform/api/resumeProgress"
import { computed, useId } from "vue"

import RowButton from "@/design/RowButton.vue"
import { recentUnder } from "@/features/history/list/touch/recentRow"
import HistoryQuote from "@/features/history/list/HistoryQuote.vue"
import KeptFromChip from "@/features/history/list/KeptFromChip.vue"
import { machineText, whenLabel } from "@/state/sessions/saved/historyRows"
import { statusText } from "@/features/history/list/statusText"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One saved session in the Recent panel: the name the user gave it, with its summary or what was
 * asked first below (without a name the summary leads), a cut-off marker, and
 * when; hover offers Resume (Open when the session runs). Open, it shows the whole summary and quotes the
 * latest messages, with View history / Resume.
 */
const props = defineProps({
  row: { type: Object, required: true },
  open: { type: Boolean, default: false },
  resuming: { type: String, default: "" },
})
defineEmits(["toggle", "view", "resume"])

const STATUS_CHIP = {
  elsewhere: "bg-aquamarine/10 text-aquamarine-shadow dark:text-aquamarine-light",
  crashed: "bg-coral/10 text-coral-shadow dark:text-coral-light",
  shutdown: "bg-amber/10 text-amber-shadow dark:text-amber-light",
  away: "bg-warm-500/10 text-warm-600 dark:text-warm-300",
  coming: "bg-warm-500/10 text-warm-600 dark:text-warm-300",
}
const { t } = useI18n()
const wordsId = useId()
const machine = computed(() => machineText(props.row, t))

const under = computed(() => recentUnder(props.row))
/** Who wrote the summary, told in the open row. */
const writtenBy = computed(() => (props.open && props.row.summary && props.row.summaryFrom ? t(`lab.history.summary.${props.row.summaryFrom}`) : ""))
const chip = computed(() => (props.row.damage ? "" : STATUS_CHIP[props.row.status]))
const resumable = computed(() => props.row.damage !== "unreadable")
</script>

<style scoped>
/* A mouse finds the button where the time stands; a finger opens the row, which has it below. */
.lab-recent-go {
  display: none;
}
@media not (pointer: coarse) {
  .group:hover > .lab-recent-go {
    display: inline-flex;
  }
  .group:hover > .lab-recent-when {
    display: none;
  }
}
</style>
