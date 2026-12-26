<template>
  <div class="kt-row kt-v2-line min-h-14 flex items-center border-b" :class="current ? 'bg-iolite/12 dark:bg-iolite/25' : ''" :data-test="`history-row-${row.key}`">
    <button type="button" class="flex-1 min-w-0 min-h-14 flex items-center gap-3 pl-4 py-2 border-0 bg-transparent text-left select-none active:bg-warm-200/60 dark:active:bg-warm-800" :class="choosing ? 'pr-4' : ''" :aria-current="current ? 'page' : undefined" :role="choosing ? 'checkbox' : undefined" :aria-checked="choosing ? chosen : undefined" data-test="history-open" @click="onClick" @contextmenu.prevent="onHold" @pointerdown="onDown" @pointermove="press.onPointerMove" @pointerup="press.onPointerUp" @pointercancel="press.onPointerCancel">
      <span v-if="choosing" class="shrink-0 w-5 text-xl" :class="chosen ? 'i-carbon-checkbox-checked-filled text-iolite dark:text-iolite-light' : 'i-carbon-checkbox text-warm-500'" />
      <SessionJar v-else :creatures="creatures" :waiting="waits" />
      <span class="flex-1 min-w-0">
        <span class="text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100 line-clamp-2 [overflow-wrap:anywhere]" data-test="history-headline"><span v-if="row.pinned" class="i-carbon-pin-filled align-[-2px] mr-1.5 text-[13px] text-warm-500" role="img" :aria-label="t('marks.pinned')" data-test="history-pinned" />{{ row.label }}</span>
        <span v-if="row.damage" class="block text-[13px] leading-[18px]" :class="row.damage === 'unreadable' ? 'text-coral-shadow dark:text-coral-light' : 'text-amber-shadow dark:text-amber-light'" data-test="history-damage"><span class="i-carbon-warning-alt align-[-2px] mr-1.5" />{{ t(`history.damage.${row.damage}`) }}</span>
        <SaidHere v-else-if="row.said" class="text-[13px] leading-[18px] text-warm-600 dark:text-warm-400 line-clamp-2" :text="row.said" :search="search" />
        <span v-else-if="under" class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400" data-test="history-asked">{{ under }}</span>
        <span class="flex flex-wrap-reverse mt-px overflow-hidden text-[13px] leading-[18px] text-warm-600 dark:text-warm-400" data-test="history-under">
          <span v-if="stands" class="max-w-full truncate mr-3.5">
            <template v-if="resuming"><span class="i-carbon-circle-dash animate-spin text-aquamarine align-[-2px] mr-1.5" />{{ resumeLabel(t, row.key) }}</template>
            <template v-else-if="stuck.length"
              ><span class="align-[-2px] mr-1.5" :class="ASKS_SIGN" /><span class="sr-only">{{ t("touch.ask.waits") }}: </span><span class="font-medium text-amber-shadow dark:text-amber-light" data-test="history-waits">{{ waitLine(stuck[0], row.label, t) }}</span>
            </template>
            <template v-else-if="open"
              ><span class="align-[-2px] mr-1.5" :class="OPEN_SIGN" /><span class="sr-only">{{ t("question.list") }}: </span><span data-test="history-left">{{ waitLine(open, row.label, t) }}</span>
            </template>
            <template v-else-if="standing"
              ><span v-if="standing.icon" :class="standing.icon" class="text-warm-500 align-[-2px] mr-1.5" /><span v-else :class="standing.dot" class="inline-block w-1.5 h-1.5 rounded-full align-[2px] mr-1.5" /><span class="inline-block align-bottom first-letter:uppercase" :class="[standing.words, standing.words ? 'font-medium' : '']" :data-test="`history-status-${standing.id}`">{{ standing.text ? t(standing.text) : statusText(row, t) }}</span>
            </template>
            <template v-if="row.failed && standing?.id !== 'failed' && !stuck.length && !open && !resuming">
              · <span class="text-coral" data-test="history-failed">{{ t("history.failed") }}</span>
            </template>
          </span>
          <!-- On a line of its own its dot falls outside. -->
          <span class="truncate" :class="stands ? '-ml-3.5 max-w-[calc(100%+0.875rem)]' : 'max-w-full'"
            ><span v-if="stands" class="inline-block w-3.5 text-center">·</span><span data-test="history-parts">{{ parts.join(" · ") }}</span></span
          >
        </span>
        <span v-if="resuming && resumeNote(t, row.key)" class="block text-[13px] leading-[18px] text-warm-600 dark:text-warm-400" role="status" data-test="history-resume-note">{{ resumeNote(t, row.key) }}</span>
      </span>
    </button>
    <button v-if="!choosing" type="button" class="shrink-0 w-12 h-11 flex items-center justify-center border-0 bg-transparent text-warm-500 active:text-iolite" :aria-label="t('history.actionsOf', { name: row.label })" aria-haspopup="dialog" :data-control="`history.more:${row.key}`" data-test="history-more" @click="$emit('more')"><span class="i-carbon-overflow-menu-horizontal text-lg" /></button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { ASKS_SIGN, OPEN_SIGN } from "@/design/signs"
import { machineText } from "@/state/sessions/saved/historyRows"
import SaidHere from "@/features/history/list/SaidHere.vue"
import { statusText } from "@/features/history/list/statusText"
import { creaturesOf, standingOf } from "@/features/history/list/touch/rowParts"
import { recentUnder } from "@/features/history/list/touch/recentRow"
import SessionJar from "@/features/history/list/touch/SessionJar.vue"
import { isPatient } from "@/features/questions/model"
import { waitLine } from "@/state/waiting/approval"
import { waitersOf } from "@/state/waiting/asks"
import { resumeLabel, resumeNote } from "@/platform/api/resumeProgress"
import { useI18n } from "@/platform/i18n/i18n"
import { useLongPress } from "@/platform/navigation/useLongPress"

/**
 * One saved session: the name the user gave it and what it is about, or that alone, then what it waits for or where it
 * stands, whether it was put away, when, on which other machine and its project. Where one line is too
 * short for all, the state goes under the rest. A damaged file is said instead of both, and
 * what was `said` there when the `search` found it by that. A tap emits `open`; the three dots
 * and a held finger `more`. While several are chosen (`choosing`) it shows whether it is.
 */
const props = defineProps({
  row: { type: Object, required: true },
  when: { type: String, default: "" },
  asks: { type: Array, default: () => [] },
  project: { type: Boolean, default: true },
  resuming: { type: Boolean, default: false },
  current: { type: Boolean, default: false },
  search: { type: String, default: "" },
  choosing: { type: Boolean, default: false },
  chosen: { type: Boolean, default: false },
})
const emit = defineEmits(["open", "more"])

const { t } = useI18n()
const under = computed(() => recentUnder(props.row))
const creatures = computed(() => creaturesOf(props.row))
// What somebody stands still for.
const stuck = computed(() => props.asks.filter((ask) => !isPatient(ask)))
const waits = computed(() => waitersOf(stuck.value))
const standing = computed(() => (props.row.damage ? null : standingOf(props.row)))
/** A question left open, while there is nothing else to say of where the session stands. */
const open = computed(() => {
  const busy = creatures.value.some((creature) => creature.status === "busy")
  const rests = !standing.value || (standing.value.id === "running" && !busy)
  return rests && !props.row.damage && !stuck.value.length ? props.asks[0] : null
})
const stands = computed(() => props.resuming || stuck.value.length > 0 || Boolean(open.value) || Boolean(standing.value))
const parts = computed(() => {
  const { keptFrom, startedBy, givenBy, gemId, studio, projectName, pwdName, hidden } = props.row
  return [hidden && t("marks.hidden"), props.when, machineText(props.row, t), keptFrom && t("machine.copy.chip", { machine: keptFrom }), gemId && "Gems", studio && t(`history.studio.${studio.part}`, { name: studio.creature }), startedBy && t("symbionts.startedBy", { name: startedBy }), givenBy && t("give.from", { name: givenBy }), projectName ? props.project && projectName : pwdName].filter(Boolean)
})

let held = false
function onHold() {
  if (held) return
  held = true
  emit("more")
}
const press = useLongPress(onHold)
function onDown(event) {
  held = false
  press.onPointerDown(event)
}
function onClick() {
  if (!held) emit("open")
}
</script>
