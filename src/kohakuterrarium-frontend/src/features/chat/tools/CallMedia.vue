<template>
  <div v-if="mediaParts.length" class="tool-batch-media" :class="mediaParts.length > 1 ? 'tool-batch-many' : ''">
    <template v-for="({ part, title }, i) in mediaParts" :key="i">
      <figure v-if="part.type === 'image_url'">
        <MediaImage :src="part.image_url.url" :alt="title" image-class="tool-batch-image kt-see-through" @dragstart="dragToolImageOut($event, part.image_url.url)" />
        <figcaption v-if="title" class="truncate kt-text-caption text-warm-500" :title="title">{{ title }}</figcaption>
      </figure>
      <GivenFile v-else class="col-span-full" :file="part.file" />
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import { MediaImage } from "@/features/markdown/media/MediaPreview.js"
import { useMediaParts } from "@/features/markdown/media/mediaResolver.js"
import GivenFile from "@/features/chat/message/given/GivenFile.vue"
import { isMediaPinned } from "./pinnedMedia.js"
import { argsOf } from "./toolArgs.js"
import { dragToolImageOut } from "./toolImageDrag.js"

/** The pictures and files that `tools` made for the user, which stay visible while the calls are closed. */
const props = defineProps({ tools: { type: Array, required: true } })

const shownMedia = useMediaParts()
const pearlHost = usePearlHost()
const mediaParts = computed(() => props.tools.filter((tool) => isMediaPinned(tool, Boolean(pearlHost))).flatMap((tool) => shownMedia(tool.resultParts).map((part) => ({ part, title: titleOf(tool) }))))
/** The name a call gave to what it made. */
function titleOf(tool) {
  const { title } = argsOf(tool) || {}
  return typeof title === "string" ? title : ""
}
</script>

<style scoped>
/* What a row of calls made stands side by side, small; a click shows one large. */
.tool-batch-many {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(9rem, 28%), 1fr));
  gap: 0.5rem;
}
.tool-batch-media > figure {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  min-width: 0;
  margin: 0;
}
.tool-batch-media :deep(.tool-batch-image) {
  display: block;
  align-self: flex-start;
  max-width: 100%;
  max-height: 35vh;
  border-radius: 0.5rem;
}
</style>
