<template>
  <div class="min-w-0" :class="words ? 'kt-text-body' : 'kt-text-caption font-mono'">
    <pre v-for="(block, i) in blocks" :key="i" class="text-block" :style="{ containIntrinsicBlockSize: `auto ${block.lines * 1.5}em` }">{{ signsShown(block.text) || "\n" }}</pre>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { signsShown } from "@/design/format/signs"

import { blocksOf } from "./blocks"

/** A text of any length, to read, select and search with the browser. `words`: sentences, not code. */
const props = defineProps({
  // In the order in which they came; each ends at the end of a line.
  pieces: { type: Array, required: true },
  words: { type: Boolean, default: false },
})

const known = new Map()
const blocks = computed(() =>
  props.pieces.flatMap((piece, at) => {
    const last = at === props.pieces.length - 1
    const before = known.get(at)
    if (before?.piece !== piece || before.last !== last) known.set(at, { piece, last, blocks: blocksOf(last ? piece : piece.replace(/\n$/, "")) })
    return known.get(at).blocks
  }),
)
</script>

<style scoped>
.text-block {
  margin: 0;
  font: inherit;
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  content-visibility: auto;
}
</style>
