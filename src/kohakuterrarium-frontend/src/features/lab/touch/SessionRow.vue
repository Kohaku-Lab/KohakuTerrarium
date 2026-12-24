<template>
  <button type="button" class="kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 py-2 border-x-0 border-t-0 border-b text-left select-none active:bg-warm-200/60 dark:active:bg-warm-800" :class="current ? 'bg-iolite/12 dark:bg-iolite/25' : ''" :aria-current="current ? 'page' : undefined" :data-test="`lab-session-${session.id}`" @click="onClick" @contextmenu.prevent="onHold" @pointerdown="onDown" @pointermove="press.onPointerMove" @pointerup="press.onPointerUp" @pointercancel="press.onPointerCancel">
    <SessionJar :creatures="session.creatures" :waiting="waits" />
    <span class="flex-1 min-w-0">
      <span class="text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100 line-clamp-2 break-words" data-test="lab-headline">{{ digest?.summary || name }}</span>
      <span class="mt-px flex items-center gap-1.5 min-w-0 text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">
        <template v-if="digest?.summary"
          ><span class="min-w-0 truncate" :class="asks.length ? 'max-w-[40%] shrink-0' : 'shrink'">{{ beside }}</span
          ><span>·</span></template
        >
        <template v-if="asks.length"
          ><span class="i-carbon-warning-alt text-amber shrink-0" /><span class="min-w-0 truncate font-medium text-amber-shadow dark:text-amber-light" data-test="lab-waits">{{ waitLine(asks[0], name, t) }}</span></template
        >
        <template v-else-if="silent"
          ><CreatureMark state="outage" /><span class="min-w-0 truncate" data-test="lab-outage">{{ [silent.who, t("outage.state")].filter(Boolean).join(" ") }}</span></template
        >
        <template v-else-if="busy"
          ><span class="i-carbon-circle-dash animate-spin text-aquamarine shrink-0" /><span class="min-w-0 truncate" data-test="lab-doing">{{ doing }}</span></template
        >
        <span v-else-if="state === 'failed'" class="shrink-0 text-coral-shadow dark:text-coral-light">{{ t("touch.lab.failed") }}</span>
        <span v-else class="shrink-0">{{ t("touch.lab.idle") }}</span>
        <template v-if="machine"
          ><span>·</span><span class="min-w-0 truncate" data-test="lab-machine">{{ machine }}</span></template
        >
        <template v-if="row?.started_by"
          ><span>·</span><span class="min-w-0 truncate" data-test="lab-started-by">{{ t("symbionts.startedBy", { name: row.started_by }) }}</span></template
        >
      </span>
    </span>
    <span v-if="finished" class="shrink-0 min-w-5 px-1.5 rounded-full bg-amber-shadow text-white text-xs leading-5 font-bold text-center" :aria-label="t('touch.lab.unseen', { n: finished })">{{ finished }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import CreatureMark from "@/design/CreatureMark.vue"
import { machineText } from "@/features/history/list/historyRows"
import { nameBeside } from "@/features/lab/model/labSessions"
import SessionJar from "@/features/lab/touch/SessionJar.vue"
import { waitLine } from "@/features/shell/waiting/approval"
import { useLongPress } from "@/platform/navigation/useLongPress"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One running session: what it is about, its name, what is asked of the
 * user (`asks`) or being done now, and on which other machine. `row` is its entry in the open-sessions list. A tap emits
 * `open`, a held finger `more`.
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
const name = computed(() => props.session.name)
const beside = computed(() => nameBeside(props.session, props.digest?.summary))
const machine = computed(() => machineText({ parts: (props.session.hosts || []).map((node_id) => ({ node_id })) }, t))
const waits = computed(() => props.asks.map((ask) => ask.who))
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
