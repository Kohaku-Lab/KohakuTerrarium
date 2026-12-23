<template>
  <div class="kt-tap kt-strip kt-v2-chrome shrink-0 flex items-stretch min-w-0" :class="top ? 'kt-strip--top h-11 flex-[1.8] mr-1.5' : 'h-[46px]'" data-test="strip" @mousedown.prevent>
    <button type="button" class="kt-strip-jar relative shrink-0 min-w-[58px] flex items-center gap-1.5 pl-3.5 pr-2.5 text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="t('touch.session.inside')" data-test="strip-jar" @click="ctx.openSheet('inside')">
      <SessionJar small :creatures="creatures" :waiting="waiting" />
      <span v-if="jobCount" class="font-mono text-[13px] text-aquamarine-shadow dark:text-aquamarine-light" data-test="strip-jobs">{{ jobCount }}</span>
      <span v-else class="i-carbon-chevron-down text-xs text-warm-400" />
    </button>
    <button v-if="tabs.length < 2" type="button" class="flex-1 min-w-0 flex items-center gap-2 pl-3 pr-3.5 text-left text-[13.5px] text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" data-test="strip-now" @click="job ? ctx.openWidget('jobs') : ctx.openSheet('inside')">
      <template v-if="job">
        <span class="i-carbon-circle-dash animate-spin text-aquamarine shrink-0" /><span class="flex-1 min-w-0 truncate font-mono text-[12.5px]">{{ job.name || job.id }}</span
        ><span class="shrink-0 font-mono text-[12.5px]">{{ elapsed }}</span>
      </template>
      <span v-else class="flex-1 min-w-0 truncate">{{ t("touch.session.noJobs") }}</span>
    </button>
    <div v-else class="flex-1 min-w-0 relative">
      <div ref="scroller" class="kt-strip-tabs h-full flex overflow-x-auto scrollbar-none" :style="{ '--fade-l': marks.left ? '14px' : '0px', '--fade-r': marks.right ? '14px' : '0px' }" role="tablist" :aria-label="t('touch.session.conversations')" @scroll.passive="mark">
        <button v-for="row in tabs" :key="row.creature?.creature_id || row.key" type="button" role="tab" class="kt-strip-tab relative shrink-0 h-11 min-w-11 px-[13px] flex items-center gap-[7px] text-[14.5px] whitespace-nowrap select-none" :class="[row.active ? 'kt-strip-tab--on font-semibold text-warm-800 dark:text-warm-100' : 'text-warm-600 dark:text-warm-400', row.waits && !row.active ? '!text-amber-shadow dark:!text-amber-light' : '']" :aria-selected="row.active" :data-test="`strip-tab-${row.key}`" @click="pick(row)" @contextmenu.prevent="about(row)" @pointerdown="onDown($event, row)" @pointermove="press.onPointerMove" @pointerup="press.onPointerUp" @pointercancel="press.onPointerCancel">
          <span v-if="row.kind === 'channel'" class="font-semibold text-aquamarine-shadow dark:text-aquamarine-light">#</span>
          <span v-else class="kt-strip-mark shrink-0 w-[1em] flex justify-center"><span v-if="row.waits" class="i-carbon-warning-alt text-[13px] text-amber" /><CreatureMark v-else :state="creatureState(row.status, row.busy)" /></span>
          <span>{{ row.name }}</span>
          <span v-if="row.privileged" class="i-carbon-security text-[13px] text-iolite/80" />
          <GuestMark v-if="row.guest" class="text-[13px]" />
          <span v-if="row.unread" class="px-1.5 rounded-full bg-amber-shadow text-white text-[11px] leading-[18px] font-bold">{{ row.unread }}</span>
        </button>
      </div>
      <template v-for="side in ['left', 'right']" :key="side">
        <span v-if="marks[side]" class="absolute top-1/2 -translate-y-1/2 w-2 h-2 rounded-full pointer-events-none" :class="[side === 'left' ? 'left-0.5' : 'right-0.5', marks[side] === 'waits' ? 'bg-amber ring-2 ring-amber/30' : 'bg-iolite-mark']" :data-test="`strip-more-${side}`" />
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"

import CreatureMark from "@/design/CreatureMark.vue"
import GuestMark from "@/design/GuestMark.vue"
import SessionJar from "@/features/lab/touch/SessionJar.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { creatureState } from "@/features/session/model/sessionModel"
import { elapsedLabel } from "@/features/session/model/widgets/widgetData"
import { insideStatus } from "@/features/session/touch/model/inside"
import { hiddenMarks, shownJob, stripTabs } from "@/features/session/touch/model/strip"
import { useLongPress } from "@/platform/navigation/useLongPress"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The strip over a phone's composer: the session in its jar, which opens all
 * that is inside it, then every conversation as a tab hanging from the chat.
 * A session with one conversation shows its running job instead. A held tab
 * tells about the creature. Touching it leaves the keyboard open. `top` draws
 * it for a phone on its side, where it stands in the header.
 */
const props = defineProps({ waiting: { type: Array, default: () => [] }, top: { type: Boolean, default: false } })

const ctx = useSessionV2()
const chat = ctx.chat
const { t } = useI18n()

const tabs = computed(() => stripTabs(ctx.instance.value, chat, props.waiting))
const creatures = computed(() => tabs.value.filter((row) => row.kind === "creature").map((row) => ({ id: row.key, name: row.name, status: insideStatus(row.creature, row.busy) })))
const jobCount = computed(() => Object.keys(chat.runningJobs || {}).length)
const job = computed(() => shownJob(chat.runningJobs))
// `_jobTick` is the chat store's 1 s clock while jobs run.
const elapsed = computed(() => (void chat._jobTick, elapsedLabel(job.value?.startedAt)))

let held = false
function about(row) {
  if (held || row.kind !== "creature") return
  held = true
  ctx.openSheet("agent", { name: row.name })
}
let pressed = null
const press = useLongPress(() => about(pressed))
function onDown(event, row) {
  held = false
  pressed = row
  press.onPointerDown(event)
}
function pick(row) {
  if (!held) chat.openTab(row.key)
}

const scroller = ref(null)
const marks = reactive({ left: "", right: "" })
const boxes = () => [...scroller.value.children].map((el) => ({ left: el.offsetLeft, right: el.offsetLeft + el.offsetWidth }))

function mark() {
  const el = scroller.value
  if (!el) return
  Object.assign(marks, hiddenMarks(tabs.value, boxes(), { left: el.scrollLeft, right: el.scrollLeft + el.clientWidth }))
}

/** Bring the open conversation's tab into the visible part. */
function reveal() {
  const el = scroller.value
  const box = el && boxes()[tabs.value.findIndex((row) => row.active)]
  if (!box) return
  if (box.left < el.scrollLeft + 10 || box.right > el.scrollLeft + el.clientWidth - 26) el.scrollLeft = box.left - 60
}

watch(
  () => chat.activeTab,
  () => nextTick(() => (reveal(), mark())),
)
watch(tabs, () => nextTick(mark))
let sizes = null
onMounted(() => {
  reveal()
  mark()
  if (typeof ResizeObserver === "undefined" || !scroller.value) return
  sizes = new ResizeObserver(mark)
  sizes.observe(scroller.value)
})
onBeforeUnmount(() => sizes?.disconnect())
</script>

<style scoped>
.kt-strip-jar::after {
  content: "";
  position: absolute;
  inset: 11px 0 11px auto;
  width: 1px;
  background: var(--v2-line-strong);
}
.kt-strip-tabs {
  padding: 0 26px 0 10px;
  mask: linear-gradient(90deg, transparent var(--fade-l), #000 calc(var(--fade-l) + 8px) calc(100% - 26px - var(--fade-r)), transparent calc(100% - var(--fade-r)));
}
.kt-strip-tab {
  border-radius: 0 0 10px 10px;
}
.kt-strip-tab--on {
  background: var(--v2-canvas);
}
.kt-strip-tab--on::before,
.kt-strip-tab--on::after {
  content: "";
  position: absolute;
  top: 0;
  width: 10px;
  height: 10px;
}
.kt-strip-tab--on::before {
  left: -10px;
  background: radial-gradient(circle at 0 100%, transparent 9.6px, var(--v2-canvas) 10.2px);
}
.kt-strip-tab--on::after {
  right: -10px;
  background: radial-gradient(circle at 100% 100%, transparent 9.6px, var(--v2-canvas) 10.2px);
}
.kt-strip--top .kt-strip-tab {
  border-radius: 10px 10px 0 0;
}
.kt-strip--top .kt-strip-tab--on::before,
.kt-strip--top .kt-strip-tab--on::after {
  top: auto;
  bottom: 0;
}
.kt-strip--top .kt-strip-tab--on::before {
  background: radial-gradient(circle at 0 0, transparent 9.6px, var(--v2-canvas) 10.2px);
}
.kt-strip--top .kt-strip-tab--on::after {
  background: radial-gradient(circle at 100% 0, transparent 9.6px, var(--v2-canvas) 10.2px);
}
</style>
