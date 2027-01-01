<template>
  <div v-if="plain || text.length > MOST_DRAWN" class="whitespace-pre-wrap break-words">{{ text }}</div>
  <MarkdownRenderer v-else :content="text" :origin="origin" />
</template>

<script setup>
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"

/** The text of something that came; `plain` and a very long one are shown as they were written. */
defineProps({
  text: { type: String, default: "" },
  plain: { type: Boolean, default: false },
  origin: { type: String, default: null },
})

// Drawing more than this takes long.
const MOST_DRAWN = 100000
</script>
