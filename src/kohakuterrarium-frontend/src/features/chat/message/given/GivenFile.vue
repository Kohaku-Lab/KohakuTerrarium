<template>
  <VideoFilePreview v-if="served && kind === 'video'" :file="file" />
  <div v-else class="max-w-full px-3 py-2 rounded-lg border border-aquamarine/20 bg-aquamarine/5 kt-text-caption text-warm-600 dark:text-warm-300">
    <div class="flex items-center gap-1.5 min-w-0">
      <span class="shrink-0 text-aquamarine" :class="ICONS[kind] || 'i-carbon-document'" />
      <a v-if="url" :href="url" :download="name" class="truncate text-inherit no-underline hover:underline" :title="name">{{ name }}</a>
      <button v-else-if="opens" type="button" class="p-0 border-0 bg-transparent text-inherit font-inherit truncate hover:underline cursor-pointer" :title="file.path" data-test="given-file-open" @click="openFile({ path: file.path })">{{ name }}</button>
      <span v-else class="truncate" :title="file.path || name">{{ name }}</span>
      <span v-if="file.size" class="shrink-0 kt-text-micro text-warm-500">{{ formatBytes(file.size) }}</span>
    </div>
    <audio v-if="url && kind === 'audio'" :src="url" controls preload="metadata" class="block mt-1.5 max-w-full" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { useFileLinks } from "@/features/markdown/fileLinks"
import { useMediaResource } from "@/features/markdown/media/mediaResolver.js"
import VideoFilePreview from "@/features/chat/message/given/VideoFilePreview.vue"

/** A file of a message: a video or sound to play, any other by its name, to save when the session has it and to open when it is in the workspace. */
const props = defineProps({ file: { type: Object, required: true } })

const ICONS = { audio: "i-carbon-music", video: "i-carbon-video" }
const kind = computed(() => (props.file.mime || "").split("/")[0])
const name = computed(() => props.file.name || props.file.path || "file")
// A path on the machine of the creature is no address.
const served = computed(() => /^(\/api\/|file:)/.test(props.file.path || ""))
const openFile = useFileLinks()
const opens = computed(() => !!openFile && !!props.file.path && !served.value)
const { url } = useMediaResource(() => (served.value && kind.value !== "video" ? props.file.path : ""), { kind: "media", name: () => name.value })
</script>
