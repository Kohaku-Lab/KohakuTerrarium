<template>
  <div ref="scroller" class="kt-file-code h-full overflow-auto" tabindex="0" data-test="file-code">
    <div v-if="wrapped" class="kt-file-code__rows">
      <div v-for="(row, i) in wrapped" :key="i" class="kt-file-code__row" :class="range && i + 1 >= range.from && i + 1 <= range.to ? 'kt-file-code__row--marked' : ''" :data-line="i + 1">
        <span class="kt-file-code__number" aria-hidden="true">{{ i + 1 }}</span>
        <!-- eslint-disable-next-line vue/no-v-html -->
        <code class="hljs" v-html="row" />
      </div>
    </div>
    <div v-else class="relative flex min-w-max min-h-full">
      <div v-if="range" class="kt-file-code__range" :style="{ top: `calc(var(--pad) + ${range.from - 1} * var(--row))`, height: `calc(${range.to - range.from + 1} * var(--row))` }" data-test="file-code-range" />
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

/** A read-only text file with line numbers; `line`..`endLine` is marked and scrolled to. `wrap` breaks long lines, unless the file has too many. */
const props = defineProps({
  text: { type: String, required: true },
  language: { type: String, default: "" },
  line: { type: Number, default: null },
  endLine: { type: Number, default: null },
  wrap: { type: Boolean, default: false },
})

const ROW_PX = 20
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
