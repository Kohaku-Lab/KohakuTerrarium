<template>
  <div ref="scroller" class="kt-file-code h-full overflow-auto" tabindex="0" data-test="file-code">
    <div class="relative flex min-w-max min-h-full">
      <div v-if="range" class="kt-file-code__range" :style="{ top: `calc(var(--pad) + ${range.from - 1} * var(--row))`, height: `calc(${range.to - range.from + 1} * var(--row))` }" data-test="file-code-range" />
      <pre class="kt-file-code__gutter" aria-hidden="true">{{ numbers }}</pre>
      <!-- eslint-disable-next-line vue/no-v-html -->
      <pre class="kt-file-code__text"><code class="hljs" v-html="html" /></pre>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"

import { countLines, highlightFile } from "@/components/session-v2/model/files/codeLines"

/** A read-only text file with line numbers; `line`..`endLine` is marked and scrolled to. */
const props = defineProps({
  text: { type: String, required: true },
  language: { type: String, default: "" },
  line: { type: Number, default: null },
  endLine: { type: Number, default: null },
})

const ROW_PX = 20
const scroller = ref(null)
const html = computed(() => highlightFile(props.text, props.language))
const lines = computed(() => Math.max(1, countLines(props.text)))
const numbers = computed(() => Array.from({ length: lines.value }, (_, i) => i + 1).join("\n"))
const range = computed(() => {
  if (!props.line || props.line > lines.value) return null
  return { from: props.line, to: Math.min(lines.value, Math.max(props.line, props.endLine || 0)) }
})

watch(
  () => [range.value, props.text],
  async () => {
    if (!range.value) return
    await nextTick()
    const el = scroller.value
    if (el) el.scrollTop = Math.max(0, (range.value.from - 1) * ROW_PX - el.clientHeight / 3)
  },
  { immediate: true },
)
</script>

<style scoped>
.kt-file-code {
  --row: 20px;
  --pad: 10px;
  background: #1a1a2e;
  color: #e0def4;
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
  color: #6e6a86;
  background: #1a1a2e;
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
.kt-file-code__range {
  position: absolute;
  inset-inline: 0;
  background: rgb(212 146 10 / 0.18);
  border-left: 2px solid #d4920a;
}
</style>
