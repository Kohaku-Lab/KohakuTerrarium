<template>
  <div class="flex flex-col gap-2 min-w-0">
    <template v-for="(part, i) in parts" :key="i">
      <AssistantText v-if="part.type === 'text'" :content="part.text || ''" breaks :origin="origin" :ui-store="room ? blockChoices : null" :ui-address="{ tab: messageId(message), turn: i, branch: 0 }" :say-blocked="room ? '' : t('room.readOnly')" @say="(text) => room?.say(text, message)" />
      <MediaImage v-else-if="part.type === 'image_url'" :src="part.image_url?.url" :name="nameOf(part)" :alt="nameOf(part) || it('chat.row.generatedImage')" />
      <VideoFilePreview v-else-if="part.type === 'file' && part.file?.mime?.startsWith('video/')" :file="part.file" />
      <component :is="opens(part) ? 'button' : 'div'" v-else-if="part.type === 'file'" class="room-file" :type="opens(part) ? 'button' : undefined" data-test="room-file" @click="opens(part) && openFile({ path: part.file.path })"
        ><span class="i-carbon-document shrink-0" /><span class="truncate">{{ part.file?.name || part.file?.path || "file" }}</span></component
      >
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useFileLinks } from "@/features/chat/markdown/fileLinks"
import { MediaImage } from "@/features/chat/markdown/MediaPreview"
import VideoFilePreview from "@/features/chat/message/VideoFilePreview.vue"
import AssistantText from "@/features/chat/message/row/AssistantText.vue"
import { blockChoices } from "@/features/room/model/blockChoices"
import { useRoom } from "@/features/room/model/room"
import { messageId } from "@/features/room/model/rows"
import { useV2T } from "@/features/session/model/v2Strings"
import { useI18n } from "@/platform/i18n/i18n"

/** What a channel message says: Markdown with its `<ui>` blocks, pictures, videos and files. */
const props = defineProps({ message: { type: Object, required: true } })

const t = useV2T()
const { t: it } = useI18n()
const room = useRoom()
const openFile = useFileLinks()
const origin = window.location.origin

const parts = computed(() => (props.message.contentParts?.length ? props.message.contentParts : [{ type: "text", text: props.message.content || "" }]))
const nameOf = (part) => part.meta?.source_name || part.file?.name || ""
const opens = (part) => !!openFile && !!part.file?.path && !part.file.path.startsWith("/api/")
</script>

<style scoped>
.room-file {
  display: inline-flex;
  align-self: flex-start;
  align-items: center;
  gap: 0.625rem;
  max-width: 100%;
  min-height: 2.5rem;
  padding: 0.375rem 0.875rem 0.375rem 0.625rem;
  border: 1px solid var(--kg-line-strong);
  border-radius: 0.625rem;
  background: var(--kg-card);
  color: inherit;
  font: inherit;
}
.room-file > :first-child {
  color: var(--kg-muted);
}
button.room-file {
  cursor: pointer;
}
button.room-file:hover {
  border-color: var(--kg-edge-iolite);
}
</style>
