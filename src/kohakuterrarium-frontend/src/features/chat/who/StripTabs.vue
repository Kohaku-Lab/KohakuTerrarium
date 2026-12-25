<template>
  <div class="flex-1 min-w-0 relative" :class="{ 'kt-strip--top': top }">
    <div ref="scroller" class="kt-strip-tabs h-full flex overflow-x-auto overflow-y-hidden scrollbar-none" :style="{ '--fade-l': marks.left ? '14px' : '0px', '--fade-r': marks.right ? '14px' : '0px' }" role="tablist" :aria-label="t('touch.session.conversations')" @scroll.passive="mark" @wheel="wheelAlong">
      <button v-for="row in tabs" :data-control="row.kind === 'channel' ? `channel.open:${row.name}` : null" :key="row.creature?.creature_id || row.key" type="button" role="tab" class="kt-strip-tab relative shrink-0 h-11 min-w-11 px-[13px] flex items-center gap-[7px] text-[14.5px] whitespace-nowrap select-none" :class="[row.active ? 'kt-strip-tab--on font-semibold text-warm-800 dark:text-warm-100' : 'text-warm-600 dark:text-warm-400', row.waits && !row.active ? '!text-amber-shadow dark:!text-amber-light' : '']" :aria-selected="row.active" :aria-label="heardAs(row)" :data-test="`strip-tab-${row.key}`" @click="pick(row)" @contextmenu.prevent="hold(row)" @pointerdown="onDown($event, row)" @pointermove="press.onPointerMove" @pointerup="press.onPointerUp" @pointercancel="press.onPointerCancel">
        <span v-if="row.kind === 'channel'" class="font-semibold text-aquamarine-shadow dark:text-aquamarine-light">#</span>
        <span v-else class="kt-strip-mark shrink-0 w-[1em] flex justify-center"><CreatureMark :state="markOfRow(row)" :class="isAsking(row.mark) ? 'text-[13px]' : ''" /></span>
        <LookFace v-if="row.creature" :id="row.creature.look" :size="22" />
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
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"

import { rowWords } from "@/design/stateWords"
import CreatureMark from "@/design/marks/CreatureMark.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"
import GuestMark from "@/design/marks/GuestMark.vue"
import { wheelAlong } from "@/design/dom/wheelAlong"
import { creatureState } from "@/state/sessions/members/creatures"
import { isAsking } from "@/state/waiting/asks"
import { hiddenMarks } from "@/features/chat/who/hiddenMarks"
import { useLongPress } from "@/platform/navigation/useLongPress"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Conversations as tabs hanging from the chat above them, in one row that
 * scrolls sideways. `tabs` are rows as `stripTabs` gives them. A tap emits
 * `pick`, a held finger `hold`. The open one is kept in view, and a mark on
 * each side tells what waits outside it. `top` hangs the tabs the other way
 * round, over what lies below them.
 */
const props = defineProps({ tabs: { type: Array, required: true }, top: { type: Boolean, default: false } })
const emit = defineEmits(["pick", "hold"])

const { t } = useI18n()

// The rows of a saved session have no mark of their own.
const markOfRow = (row) => row.mark || creatureState(row.status, row.busy)
const heardAs = (row) => rowWords(row, { state: markOfRow(row), unread: row.unread, t })

let held = false
function hold(row) {
  if (held || row.kind !== "creature") return
  held = true
  emit("hold", row)
}
let pressed = null
const press = useLongPress(() => hold(pressed))
function onDown(event, row) {
  held = false
  pressed = row
  press.onPointerDown(event)
}
function pick(row) {
  if (!held) emit("pick", row)
}

const scroller = ref(null)
const marks = reactive({ left: "", right: "" })
const boxes = () => [...scroller.value.children].map((el) => ({ left: el.offsetLeft, right: el.offsetLeft + el.offsetWidth }))

function mark() {
  const el = scroller.value
  if (!el) return
  Object.assign(marks, hiddenMarks(props.tabs, boxes(), { left: el.scrollLeft, right: el.scrollLeft + el.clientWidth }))
}

/** Bring the open conversation's tab into the visible part. */
function reveal() {
  const el = scroller.value
  const box = el && boxes()[props.tabs.findIndex((row) => row.active)]
  if (!box) return
  if (box.left < el.scrollLeft + 10 || box.right > el.scrollLeft + el.clientWidth - 26) el.scrollLeft = box.left - 60
}

let sizes = null
let reveals = true
function measure() {
  if (reveals) reveal()
  reveals = false
  mark()
}
/** Measure once the page has its layout: asking for a place before that has all of it laid out one more time. */
async function measureLater() {
  await nextTick()
  if (!sizes) return measure()
  sizes.disconnect()
  if (scroller.value) sizes.observe(scroller.value)
}
watch([() => props.tabs.find((row) => row.active)?.key, () => props.tabs.length], () => (reveals = true))
watch(() => props.tabs, measureLater)
onMounted(() => {
  if (typeof ResizeObserver !== "undefined") sizes = new ResizeObserver(measure)
  void measureLater()
})
onBeforeUnmount(() => sizes?.disconnect())
</script>

<style scoped>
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
