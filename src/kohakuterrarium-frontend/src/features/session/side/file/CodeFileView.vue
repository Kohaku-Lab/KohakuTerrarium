<template>
  <div ref="scroller" class="kt-file-code h-full overflow-auto" :class="picking ? 'kt-file-code--picking' : ''" tabindex="0" data-test="file-code" @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp" @pointercancel="giveUp" @pointerleave="onLeave">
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
      <pre class="kt-file-code__text"><code class="hljs" v-html="html" /></pre>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"

import { countLines, highlightFile, htmlLines } from "@/features/session/model/files/codeLines"
import "@/features/chat/message/code-theme.css"

/** A read-only text file with line numbers; `line`..`endLine` is marked and scrolled to. `wrap` breaks long lines, unless the file has too many. While `picking`, a click or drag takes lines and emits `pick` with `{from, to}`. */
const props = defineProps({
  text: { type: String, required: true },
  language: { type: String, default: "" },
  line: { type: Number, default: null },
  endLine: { type: Number, default: null },
  wrap: { type: Boolean, default: false },
  picking: { type: Boolean, default: false },
})
const emit = defineEmits(["pick"])

const ROW_PX = 20
const PAD_PX = 10
const MAX_WRAPPED = 5000
const scroller = ref(null)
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
const marked = computed(() => picked.value || range.value)

function lineAt(event) {
  const row = event.target.closest?.("[data-line]")
  if (row) return Number(row.dataset.line)
  const { top } = scroller.value.getBoundingClientRect()
  const line = Math.floor((event.clientY - top + scroller.value.scrollTop - PAD_PX) / ROW_PX) + 1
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
  --row: 20px;
  --pad: 10px;
  background: var(--kg-code);
  color: var(--kg-text);
  font-size: 12px;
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
.kt-file-code__range {
  position: absolute;
  inset-inline: 0;
  background: color-mix(in srgb, var(--kg-mark-amber) 18%, transparent);
  border-left: 2px solid var(--kg-mark-amber);
}
</style>
