<template>
  <div class="h-full min-h-0 flex flex-col" data-test="pearl-draft">
    <div v-if="draft.kind === 'doc'" ref="page" :style="textZoom('canvas')" class="flex-1 min-h-0 overflow-auto" @scroll="onScroll">
      <div class="pearl-doc md-document max-w-3xl mx-auto px-5 py-4 kt-text-emphasis text-warm-800 dark:text-warm-200"><MarkdownRenderer :content="draft.text" :can-pin="false" /></div>
    </div>
    <div v-else-if="drawn" class="flex-1 min-h-0 flex p-4 bg-warm-100 dark:bg-warm-950"><img :src="drawn" :alt="draft.title" class="kt-see-through m-auto w-full max-w-160 max-h-full rounded object-contain" data-test="pearl-draft-image" /></div>
    <div v-else class="flex-1 min-h-0"><CodeFileView ref="code" :style="textZoom('canvas')" :text="draft.text" :language="language" @scroll="onScroll" /></div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from "vue"

import MarkdownRenderer from "@/features/chat/markdown/MarkdownRenderer.vue"
import { pearlLanguage } from "@/features/canvas/cards/pearlText"
import { svgDraft } from "@/features/canvas/look/svgDraft"
import CodeFileView from "@/features/session/side/file/CodeFileView.vue"
import { textZoom } from "@/platform/textSize/sizes"

/**
 * A pearl while its creature still writes it: a document as it reads, a picture as
 * far as it is drawn, anything else as source. The end stays in view until the user scrolls away from it.
 */
const props = defineProps({
  // `{kind, title, text}`
  draft: { type: Object, required: true },
})

const NEAR_END_PX = 40
// Colouring a longer text on every change takes too long.
const MAX_COLOURED = 40_000

const page = ref(null)
const code = ref(null)
const language = computed(() => (props.draft.text.length > MAX_COLOURED ? "plaintext" : pearlLanguage(props.draft)))
const drawn = computed(() => (props.draft.kind === "image" ? svgDraft(props.draft.text) : ""))
const scroller = () => page.value || code.value?.$el
let follows = true

function onScroll(event) {
  const el = event.target
  follows = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_END_PX
}
async function toEnd() {
  if (!follows) return
  await nextTick()
  const el = scroller()
  if (el) el.scrollTop = el.scrollHeight
}
onMounted(toEnd)
watch(() => props.draft.text, toEnd)
</script>
