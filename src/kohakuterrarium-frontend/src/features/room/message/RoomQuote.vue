<template>
  <component :is="id ? 'button' : 'div'" :type="id ? 'button' : undefined" class="room-quote kt-tap-around" :class="{ 'room-quote--line': oneLine }" :title="id ? t('room.jump') : undefined" data-test="room-quote" @click="id && $emit('jump', id)">
    <b class="truncate">{{ mine ? t("room.you") : quote.sender }}</b>
    <span class="truncate">{{ line }}</span>
  </component>
</template>

<script setup>
import { computed } from "vue"

import { inLanguage, quoteOf } from "@/features/room/model/rows"
import { useV2T } from "@/features/session/model/v2Strings"

/** The beginning of the message that is answered; with an `id` a click goes there. */
const props = defineProps({
  quote: { type: Object, required: true },
  id: { type: String, default: "" },
  oneLine: { type: Boolean, default: false },
})
defineEmits(["jump"])

const t = useV2T()
const mine = computed(() => props.quote.sender === "human" && !props.quote.sender_id)
const line = computed(() => inLanguage(quoteOf({ content: props.quote.text || "" }).text, t) || "…")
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
  text-align: start;
}
.room-quote--line {
  grid-template-columns: auto minmax(0, 1fr);
  column-gap: 0.5em;
}
.room-quote b {
  color: var(--kg-text-2);
  font-weight: 600;
}
button.room-quote {
  cursor: pointer;
}
button.room-quote:hover span {
  color: var(--kg-text-2);
}
</style>
