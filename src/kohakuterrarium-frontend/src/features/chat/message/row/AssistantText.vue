<template>
  <!-- Assistant text: Markdown, with each inline <ui> block drawn as a kt.ui tree. -->
  <MarkdownRenderer v-if="!segments" :content="shown" :whole="!streaming" :breaks="breaks" :origin="origin" :can-pin="canPin" />
  <div v-else class="kt-assistant-text" data-test="assistant-text">
    <template v-for="(segment, i) in segments" :key="`${i}:${segment.kind}`">
      <MarkdownRenderer v-if="segment.kind === 'markdown'" :content="segment.text" :whole="!streaming" :breaks="breaks" :origin="origin" :can-pin="canPin" />
      <ExtensionFenceBlock v-else-if="segment.kind === 'fence'" :id="segment.id" :source="segment.source" @say="(text) => emit('say', text)" />
      <InlineUiBlock v-else :source="segment.source" :closed="segment.closed" :streaming="streaming" :can-open-canvas="canOpenCanvas" :binding="bindingFor(blockIds[i])" :say-blocked="sayBlocked" @say="(text) => emit('say', text)" @open-canvas="(payload) => emit('open-canvas', payload)" />
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import ExtensionFenceBlock from "@/ext/kinds/chat/ExtensionFenceBlock.vue"
import { splitFences } from "@/ext/kinds/chat/fenceSplit"
import { renderersIn } from "@/ext/kinds/chat/messageRenderers"
import { blockIdsFor } from "@/features/chat/widgets/ktui/check/blockId.js"
import InlineUiBlock from "@/features/chat/widgets/ktui/InlineUiBlock.vue"
import { usePacedContent } from "./pacedContent.js"
import { mayHaveMarkup, splitMarkup } from "@/features/chat/widgets/ktui/markup/index.js"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { provideAnswerStickers } from "@/features/markdown/stickers"

const props = defineProps({
  content: { type: String, default: "" },
  breaks: { type: Boolean, default: false },
  origin: { type: String, default: null },
  // Whether its code can be opened on the canvas, where there is one.
  canPin: { type: Boolean, default: true },
  streaming: { type: Boolean, default: false },
  canOpenCanvas: { type: Boolean, default: false },
  // The chat store and ``{tab, turn, branch}`` of this reply; without them block state stays local.
  uiStore: { type: Object, default: null },
  uiAddress: { type: Object, default: null },
  // Set where a block's ``send`` must not post (for example a sub-agent view): the tooltip text.
  sayBlocked: { type: String, default: "" },
  // An answer of the creature itself, which may name a sticker by a mood.
  answers: { type: Boolean, default: false },
})
if (props.answers) provideAnswerStickers()

const emit = defineEmits(["say", "open-canvas"])

// Null keeps the plain single-renderer path for text without any <ui> block or extension fence.
// Parsers read a paced copy, so a fast stream does not re-split the reply per chunk.
const shown = usePacedContent(
  () => props.content,
  () => props.streaming,
)

const segments = computed(() => {
  const fenceIds = renderersIn(shown.value)
  const hasMarkup = mayHaveMarkup(shown.value, { streaming: props.streaming })
  if (!hasMarkup && !fenceIds.length) return null
  let parts = hasMarkup ? splitMarkup(shown.value, { streaming: props.streaming }) : [{ kind: "markdown", text: shown.value }]
  if (fenceIds.length) parts = parts.flatMap((part) => (part.kind === "markdown" ? splitFences(part.text, fenceIds) : [part]))
  if (parts.length === 1 && parts[0].kind === "markdown" && parts[0].text === shown.value) return null
  return parts
})

const blockIds = computed(() => blockIdsFor(segments.value || []))

const bindings = new Map()

/** State binding of one block: stored per reply when addressable, held until then. */
function bindingFor(block) {
  const store = props.uiStore
  const address = props.uiAddress
  if (!store || !address?.tab || !block) return null
  const { tab, turn, branch } = address
  const keyed = Number.isInteger(turn) && Number.isInteger(branch)
  const key = keyed ? `${tab}|${turn}:${branch}:${block}` : `${tab}|${block}`
  const known = bindings.get(key)
  if (known?.store === store) return known.binding
  const binding = {
    key,
    get state() {
      return keyed ? store.inlineUiStateOf(tab, turn, branch, block) : null
    },
    set(patch) {
      if (keyed) store.setInlineUiState(tab, turn, branch, block, patch)
      else store.holdInlineUiState(tab, block, patch)
    },
    claim() {
      if (keyed) store.claimInlineUiState(tab, turn, branch, block)
    },
  }
  bindings.set(key, { store, binding })
  return binding
}
</script>
