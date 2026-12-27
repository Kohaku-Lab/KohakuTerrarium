<template>
  <component :is="id ? 'button' : 'div'" :type="id ? 'button' : undefined" class="room-quote kt-tap-around" :class="{ 'room-quote--line': oneLine || brief, 'room-quote--brief': brief }" :title="id ? t('room.jump') : undefined" data-test="room-quote" @click="id && $emit('jump', id)">
    <span v-if="brief" class="room-quote__sign i-carbon-reply" />
    <RoomFace v-if="brief && !mine" class="room-quote__face" :name="quote.sender" />
    <b class="truncate">{{ mine ? t("room.you") : quote.sender }}</b>
    <span class="truncate">{{ line }}</span>
  </component>
</template>

<script setup>
import { computed } from "vue"

import RoomFace from "@/features/chat/room/RoomFace.vue"
import { lineOf } from "@/features/chat/room/rows"
import { splitMentions, useMentions } from "@/features/markdown/mentions"
import { useV2T } from "@/platform/i18n/sessionTexts"

/** The beginning of the message that is answered; with an `id` a click goes there. */
const props = defineProps({
  quote: { type: Object, required: true },
  id: { type: String, default: "" },
  // One small line with the face of who wrote it.
  brief: { type: Boolean, default: false },
  oneLine: { type: Boolean, default: false },
})
defineEmits(["jump"])

const t = useV2T()
const mine = computed(() => props.quote.sender === "human" && !props.quote.sender_id)
const mentions = useMentions()
// The user is called here what the message itself calls them.
const line = computed(() => {
  const text = lineOf(props.quote.text, t)
  const names = mentions?.names() || []
  if (!names.length) return text || "…"
  const said = splitMentions(text, names).map((piece) => piece.text ?? `@${piece.me ? mentions.me() : piece.name}`)
  return said.join("") || "…"
})
</script>

<style scoped>
.room-quote {
  display: grid;
  width: 100%;
  min-width: 0;
  padding: 1px 6px 1px 10px;
  border: 0;
  border-inline-start: 3px solid var(--kg-mark-taaffeite);
  background: none;
  color: var(--kg-muted);
  font: inherit;
  font-size: var(--kt-fs-caption);
  line-height: 1.5;
  text-align: left;
}
.room-quote--line {
  grid-template-columns: auto minmax(0, 1fr);
  column-gap: 0.5em;
}
.room-quote b {
  color: var(--kg-text-2);
  font-weight: 600;
}
.room-quote.room-quote--brief {
  display: flex;
  align-items: center;
  gap: 0.3125rem;
  padding: 0;
  border: 0;
  line-height: 1.5;
}
.room-quote.room-quote--brief b {
  flex: none;
  max-width: 45%;
  font-weight: 500;
}
.room-quote__face {
  width: 1rem;
  height: 1rem;
  font-size: var(--kt-fs-micro);
}
.room-quote__sign {
  flex: none;
  color: var(--kg-mark-taaffeite);
}
button.room-quote {
  cursor: pointer;
}
button.room-quote:hover span {
  color: var(--kg-text-2);
}
</style>
