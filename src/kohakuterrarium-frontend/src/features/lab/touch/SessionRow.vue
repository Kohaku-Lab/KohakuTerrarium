<template>
  <div class="kt-row kt-v2-line min-h-14 flex items-center border-b" :class="current ? 'bg-iolite/12 dark:bg-iolite/25' : ''">
    <button type="button" class="flex-1 min-w-0 min-h-14 flex items-center gap-3 pl-4 py-2 border-0 bg-transparent text-left select-none active:bg-warm-200/60 dark:active:bg-warm-800" :aria-current="current ? 'page' : undefined" :data-test="`lab-session-${session.id}`" @click="onClick" @contextmenu.prevent="onHold" @pointerdown="onDown" @pointermove="press.onPointerMove" @pointerup="press.onPointerUp" @pointercancel="press.onPointerCancel">
      <SessionJar :creatures="session.creatures" :waiting="waits" />
      <span class="flex-1 min-w-0">
        <span class="text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100 line-clamp-2 break-words" data-test="lab-headline">{{ headline }}</span>
        <span v-if="digest?.title && digest.summary" class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400" data-test="lab-about">{{ digest.summary }}</span>
        <RoomLine v-if="room" :room="room" class="block truncate text-[13px] leading-[18px]" :class="count ? 'text-warm-800 dark:text-warm-100' : 'text-warm-600 dark:text-warm-400'" />
        <span class="mt-px block [container-type:inline-size] text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">
          <span class="flex flex-wrap gap-x-1.5 h-[18px] overflow-hidden">
            <span class="max-w-full flex items-center gap-1.5">
              <template v-if="digest?.summary && !digest.title"
                ><span class="[max-width:50cqi] truncate" :class="busy && !waits.length ? 'shrink-0' : 'min-w-0'" data-test="lab-beside">{{ beside }}</span
                ><span>·</span></template
              >
              <template v-if="waits.length"
                ><span class="shrink-0" :class="ASKS_SIGN" /><span class="shrink-0 font-medium text-amber-shadow dark:text-amber-light" data-test="lab-waits">{{ t("question.list") }}</span></template
              >
              <template v-else-if="silent"
                ><CreatureMark state="outage" /><span class="min-w-0 truncate" data-test="lab-outage">{{ [silent.who, t("outage.state")].filter(Boolean).join(" ") }}</span></template
              >
              <template v-else-if="busy"
                ><span class="i-carbon-circle-dash animate-spin text-aquamarine shrink-0" /><span class="min-w-0 truncate" data-test="lab-doing">{{ doing }}</span></template
              >
              <span v-else-if="state === 'failed'" class="shrink-0 text-coral-shadow dark:text-coral-light" data-test="lab-failed">{{ [t("touch.lab.failed"), rested].filter(Boolean).join(" · ") }}</span>
              <template v-else-if="asks.length"
                ><span class="i-carbon-help shrink-0" /><span class="shrink-0" data-test="lab-asked">{{ t("question.list") }}</span></template
              >
              <span v-else class="shrink-0" data-test="lab-rested">{{ rested || t("touch.lab.idle") }}</span>
            </span>
            <span v-if="machine" class="max-w-full truncate"
              >· <span data-test="lab-machine">{{ machine }}</span></span
            >
            <span v-if="row?.last_known?.length" class="max-w-full truncate"
              >· <span data-test="lab-last-known">{{ t("machine.lastKnown") }}</span></span
            >
            <span v-if="row?.started_by" class="max-w-full truncate"
              >· <span data-test="lab-started-by">{{ t("symbionts.startedBy", { name: row.started_by }) }}</span></span
            >
          </span>
        </span>
      </span>
      <span v-if="count" class="shrink-0 min-w-5 px-1.5 rounded-full bg-amber-shadow text-white text-xs leading-5 font-bold text-center" :aria-label="t(room ? 'touch.lab.newInRooms' : 'touch.lab.unseen', { n: count })" data-test="lab-new-count">{{ count }}</span>
    </button>
    <button type="button" class="shrink-0 w-12 h-11 flex items-center justify-center border-0 bg-transparent text-warm-500 active:text-iolite" :aria-label="t('history.actionsOf', { name: headline })" aria-haspopup="dialog" data-test="lab-session-more" @click="$emit('more')"><span class="i-carbon-overflow-menu-horizontal text-lg" /></button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { ASKS_SIGN } from "@/design/signs"
import CreatureMark from "@/design/marks/CreatureMark.vue"
import { nameBeside } from "@/features/lab/model/labSessions"
import { machineText, whenLabel } from "@/state/sessions/saved/historyRows"
import RoomLine from "@/features/lab/shared/RoomLine.vue"
import SessionJar from "@/features/history/list/touch/SessionJar.vue"
import { useRoomsStore } from "@/state/rooms/rooms"
import { isPatient } from "@/features/questions/model"
import { waitersOf } from "@/state/waiting/asks"
import { useLongPress } from "@/platform/navigation/useLongPress"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One running session: the name the user gave it and what it is about, or that alone and what KT calls it; what was said last in the channels of a team, and that it waits for the
 * user (`asks`, told in full above), what is being done now, or when it last was at work, and on which other machine. `row` is its entry in the open-sessions list. A tap emits
 * `open`; the three dots and a held finger `more`.
 */
const props = defineProps({
  session: { type: Object, required: true },
  digest: { type: Object, default: null },
  row: { type: Object, default: null },
  asks: { type: Array, default: () => [] },
  finished: { type: Number, default: 0 },
  current: { type: Boolean, default: false },
})
const emit = defineEmits(["open", "more"])

const { t } = useI18n()
const rooms = useRoomsStore()
// In a team every message wakes someone: what counts is what was said in its channels.
const room = computed(() => rooms.newestOf(props.session.id))
const count = computed(() => (room.value ? rooms.newIn(props.session.id) : props.finished))
const name = computed(() => props.session.name)
const headline = computed(() => props.digest?.title || props.digest?.summary || name.value)
const beside = computed(() => nameBeside(props.session, props.digest?.summary))
const waits = computed(() => waitersOf(props.asks.filter((ask) => !isPatient(ask))))
const rested = computed(() => whenLabel(props.row?.turn?.ended_at || props.digest?.lastActive, t))
const machine = computed(() => machineText({ parts: (props.session.hosts || []).map((node_id) => ({ node_id })) }, t))
const state = computed(() => props.row?.turn?.state || "")
const busy = computed(() => (state.value ? state.value === "running" : !!props.session.counts.busy))
const silent = computed(() => {
  const turn = props.row?.turn
  if (!busy.value || !(turn ? turn.outage && !turn.outage.who : props.session.outage)) return null
  return { who: props.session.size > 1 ? turn?.creature : "" }
})
const doing = computed(() => {
  const turn = props.row?.turn
  const who = props.session.size > 1 ? turn?.creature : ""
  return [who, turn?.job || t("touch.lab.working")].filter(Boolean).join(" ")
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
