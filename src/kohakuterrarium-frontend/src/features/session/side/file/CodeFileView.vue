<template>
  <div ref="scroller" class="kt-file-code h-full overflow-auto" :class="picking ? 'kt-file-code--picking' : ''" tabindex="0" data-test="file-code" @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp" @pointercancel="giveUp" @pointerleave="onLeave" @click="onTap">
    <div v-if="wrapped" class="kt-file-code__rows">
      <div v-for="(row, i) in wrapped" :key="i" class="kt-file-code__row" :class="marked && i + 1 >= marked.from && i + 1 <= marked.to ? 'kt-file-code__row--marked' : ''" :data-line="i + 1">
        <span class="kt-file-code__number" aria-hidden="true">{{ i + 1 }}</span>
        <!-- eslint-disable-next-line vue/no-v-html -->
        <code class="hljs" v-html="row" />
      </div>
    </div>
    <div v-else class="relative flex min-w-max min-h-full">
      <div v-if="marked" class="kt-file-code__range" :style="{ top: `calc(var(--pad) + ${marked.from - 1} * var(--row))`, height: `calc(${marked.to - marked.from + 1} * var(--row))` }" data-test="file-code-range" />
      <pre class="kt-file-code__gutter" aria-hidden="true">{{ numbers }}</pre>
      <!-- eslint-disable-next-line vue/no-v-html -->
      <pre class="kt-file-code__text"><code ref="code" class="hljs" v-html="html" /></pre>
    </div>
    <div v-if="taken" class="kt-file-code__bar" :style="taken.bar"><slot name="mark" /></div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue"

import { countLines, highlightFile, htmlLines } from "@/features/session/model/files/codeLines"
import { cssZoom } from "@/platform/textSize/cssZoom"
import "@/features/chat/message/code-theme.css"

/** A read-only text file with line numbers; `line`..`endLine` is marked and scrolled to. `wrap` breaks long lines, unless the file has too many. While `picking`, a click or drag takes lines and emits `pick` with `{from, to}`. With `asks` "mark", selected text emits `mark` with its lines, which stay marked with the slot `mark` beside them until a press in the text, then null; with "tap" a tapped line emits `tap`. `chosen` marks the lines the caller took. */
const props = defineProps({
  text: { type: String, required: true },
  language: { type: String, default: "" },
  line: { type: Number, default: null },
  endLine: { type: Number, default: null },
  wrap: { type: Boolean, default: false },
  picking: { type: Boolean, default: false },
  asks: { type: String, default: "" },
  chosen: { type: Object, default: null },
})
const emit = defineEmits(["pick", "mark", "tap"])

const ROW_PX = 20
const PAD_PX = 10
const MAX_WRAPPED = 5000
const BAR_PX = 40
const scroller = ref(null)
const code = ref(null)
const html = computed(() => highlightFile(props.text, props.language))
const lines = computed(() => Math.max(1, countLines(props.text)))
const numbers = computed(() => Array.from({ length: lines.value }, (_, i) => i + 1).join("\n"))
const wrapped = computed(() => (props.wrap && lines.value <= MAX_WRAPPED ? htmlLines(html.value).slice(0, lines.value) : null))
const range = computed(() => {
  if (!props.line || props.line > lines.value) return null
  return { from: props.line, to: Math.min(lines.value, Math.max(props.line, props.endLine || 0)) }
})

// The lines under the pointer; `start` is where a press began.
const picked = ref(null)
let start = 0
const marked = computed(() => picked.value || props.chosen || taken.value?.lines || range.value)

function lineAt(event) {
  const row = event.target.closest?.("[data-line]")
  if (row) return Number(row.dataset.line)
  const { top } = scroller.value.getBoundingClientRect()
  const line = Math.floor(((event.clientY - top) / cssZoom(scroller.value) + scroller.value.scrollTop - PAD_PX) / ROW_PX) + 1
  return Math.min(lines.value, Math.max(1, line))
}
function mark(event) {
  const line = lineAt(event)
  const from = start || line
  picked.value = { from: Math.min(from, line), to: Math.max(from, line) }
}
function onDown(event) {
  if (!props.picking || event.button) return
  start = lineAt(event)
  mark(event)
}
function onMove(event) {
  // A finger that moves scrolls.
  if (props.picking && event.pointerType !== "touch") mark(event)
}
function onUp(event) {
  if (!props.picking || !start) return
  mark(event)
  const lines = picked.value
  start = 0
  picked.value = null
  emit("pick", lines)
}
function onLeave() {
  if (!start) picked.value = null
}
function giveUp() {
  start = 0
  picked.value = null
}
watch(() => props.picking, giveUp)

function onTap(event) {
  if (props.asks !== "tap" || String(globalThis.getSelection?.() || "")) return
  emit("tap", lineAt(event))
}

const SELECTION_SETTLES_MS = 120
// The lines taken by selecting text, and where the slot beside them lies.
const taken = shallowRef(null)
let selecting = null
const breaksIn = (text) => text.split("\n").length - 1

/** The lines the selected text stands in: null for a mere cursor in it, undefined when the selection is elsewhere. */
function selectedLines() {
  const selection = globalThis.getSelection?.()
  if (!selection?.rangeCount || !code.value?.contains(selection.anchorNode)) return undefined
  const chosen = selection.getRangeAt(0)
  const text = String(chosen).replace(/\n$/, "")
  if (!text) return null
  const before = document.createRange()
  before.setStart(code.value, 0)
  before.setEnd(chosen.startContainer, chosen.startOffset)
  const from = breaksIn(String(before)) + 1
  return { from, to: Math.min(lines.value, from + breaksIn(text)) }
}
function take(found) {
  if (!found && !taken.value) return
  emit("mark", found)
  if (!found) return void (taken.value = null)
  const { scrollTop, scrollLeft, clientHeight } = scroller.value
  const below = PAD_PX + found.to * ROW_PX
  const top = Math.max(scrollTop, Math.min(below, scrollTop + clientHeight - BAR_PX))
  taken.value = { lines: found, bar: { top: `${top}px`, left: `${scrollLeft + 56}px` } }
}
function onSelectionChange() {
  if (props.asks !== "mark") return
  clearTimeout(selecting)
  selecting = setTimeout(() => {
    const found = selectedLines()
    if (found !== undefined) take(found)
  }, SELECTION_SETTLES_MS)
}
onMounted(() => document.addEventListener("selectionchange", onSelectionChange))
onBeforeUnmount(() => {
  document.removeEventListener("selectionchange", onSelectionChange)
  clearTimeout(selecting)
  take(null)
})
watch(
  () => props.text,
  () => take(null),
)

watch(
  () => [range.value, props.text, props.wrap],
  async () => {
    if (!range.value) return
    await nextTick()
    const el = scroller.value
    if (!el) return
    const row = el.querySelector(`[data-line="${range.value.from}"]`)
    const top = row ? row.offsetTop : (range.value.from - 1) * ROW_PX
    el.scrollTop = Math.max(0, top - el.clientHeight / 3)
  },
  { immediate: true },
)
</script>

<style scoped>
.kt-file-code {
  position: relative;
  --row: 21px;
  --pad: 10px;
  background: var(--kg-code);
  color: var(--kg-text);
  font-size: var(--kt-fs-code);
}
.kt-file-code--picking {
  cursor: crosshair;
  user-select: none;
}
.kt-file-code__gutter,
.kt-file-code__text,
.kt-file-code__text code {
  margin: 0;
  background: none;
  font-family: var(--font-mono, ui-monospace, "Cascadia Mono", Consolas, monospace);
  font-size: inherit;
  line-height: var(--row);
  white-space: pre;
  tab-size: 4;
}
.kt-file-code__gutter {
  position: sticky;
  left: 0;
  z-index: 1;
  min-width: 3rem;
  padding: var(--pad) 10px var(--pad) 12px;
  text-align: right;
  color: var(--kg-faint);
  background: var(--kg-code);
  user-select: none;
}
.kt-file-code__text {
  position: relative;
  padding: var(--pad) 16px var(--pad) 6px;
}
.kt-file-code__text code {
  display: block;
  padding: 0;
}
.kt-file-code__rows {
  padding: var(--pad) 0;
}
.kt-file-code__row {
  display: flex;
  min-height: var(--row);
}
.kt-file-code__row--marked {
  background: color-mix(in srgb, var(--kg-mark-amber) 18%, transparent);
  box-shadow: inset 2px 0 0 var(--kg-mark-amber);
}
.kt-file-code__number {
  flex: none;
  width: 3rem;
  padding-right: 10px;
  text-align: right;
  color: var(--kg-faint);
  user-select: none;
}
.kt-file-code__number,
.kt-file-code__row code {
  font-family: var(--font-mono, ui-monospace, "Cascadia Mono", Consolas, monospace);
  font-size: inherit;
  line-height: var(--row);
}
.kt-file-code__row code {
  flex: 1;
  min-width: 0;
  padding: 0 10px 0 calc(6px + 2ch);
  text-indent: -2ch;
  background: none;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  tab-size: 4;
}
.kt-file-code__bar {
  position: absolute;
  z-index: 2;
}
.kt-file-code__range {
  position: absolute;
  inset-inline: 0;
  background: color-mix(in srgb, var(--kg-mark-amber) 18%, transparent);
  border-left: 2px solid var(--kg-mark-amber);
}
</style>
