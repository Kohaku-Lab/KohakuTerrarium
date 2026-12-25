<template>
  <div class="h-full overflow-auto px-5 py-4 kt-text-emphasis" :class="markable ? 'kt-shown-text' : ''" data-test="shown-text" @click="onClick">
    <div ref="body"><MarkdownRenderer :content="text" /></div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from "vue"

import MarkdownRenderer from "@/features/chat/markdown/MarkdownRenderer.vue"
import { lineOfWords } from "@/features/questions/shown/textPlace"

/** A Markdown text; with `markable` a paragraph, or the words marked in it, emits `pick` with `{line, words}`. It stays marked while it is `picked`. */
const props = defineProps({
  text: { type: String, required: true },
  markable: { type: Boolean, default: false },
  picked: { type: Boolean, default: false },
})
const emit = defineEmits(["pick"])

const BLOCKS = "li, p, h1, h2, h3, h4, h5, h6, tr, pre"
const PICKED = "is-picked"
const body = ref(null)
let block = null

function mark(next) {
  block?.classList.remove(PICKED)
  block = next
  block?.classList.add(PICKED)
}
watch(
  () => props.picked,
  (now) => now || mark(null),
)
onBeforeUnmount(() => mark(null))

function onClick(event) {
  if (!props.markable || event.target.closest("a, button, img")) return
  const chosen = window.getSelection()
  const range = chosen?.rangeCount && !chosen.isCollapsed ? chosen.getRangeAt(0) : null
  const marked = range && body.value.contains(range.commonAncestorContainer) ? range : null
  const from = marked ? marked.startContainer.parentElement : event.target
  const found = from.closest(BLOCKS)
  const words = (marked ? String(chosen) : found?.textContent || "").replace(/\s+/g, " ").trim()
  if (!words || !found || !body.value.contains(found)) return
  const before = document.createRange()
  before.setStart(body.value, 0)
  if (marked) before.setEnd(marked.startContainer, marked.startOffset)
  else before.setEndBefore(found)
  emit("pick", { line: lineOfWords(props.text, words, String(before)), words })
  mark(found)
}
</script>

<style scoped>
.kt-shown-text :deep(:is(li, p, h1, h2, h3, h4, h5, h6, tr, pre)) {
  border-radius: 0.25rem;
  cursor: pointer;
}
@media (hover: hover) {
  .kt-shown-text :deep(:is(li, p, h1, h2, h3, h4, h5, h6, tr, pre):hover:not(.is-picked, :has(:is(li, p):hover))) {
    background: rgb(120 110 98 / 0.12);
  }
}
.kt-shown-text :deep(.is-picked) {
  background: color-mix(in srgb, var(--kg-mark-iolite) 18%, transparent);
}
</style>
