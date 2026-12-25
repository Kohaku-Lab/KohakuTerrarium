<template>
  <button type="button" class="room-hit" :title="t('room.jump')" :data-test="`room-hit-${hit.message_id}`" @click="$emit('go')">
    <span class="room-hit__head"
      ><span v-if="decided" class="i-carbon-checkmark-outline shrink-0 text-aquamarine-shadow dark:text-aquamarine-light" /><b class="truncate">{{ mine ? t("room.you") : sender }}</b
      ><time class="shrink-0">{{ momentOf(at, locale) }}</time></span
    >
    <span class="room-hit__text">{{ inLanguage(plain(hit.text), t) }}</span>
  </button>
</template>

<script setup>
import { computed, inject } from "vue"

import { inLanguage, isMine, momentOf, plain } from "@/features/room/model/rows"
import { useV2T } from "@/features/session/model/v2Strings"
import { useI18n } from "@/platform/i18n/i18n"

/** One message on a list of a room: who wrote it when, and its words. */
const props = defineProps({
  hit: { type: Object, required: true },
  decided: { type: Boolean, default: false },
})
defineEmits(["go"])

const t = useV2T()
const { locale } = useI18n()
const chat = inject("chatStore", null)
const sender = computed(() => chat?.creatureNames?.[props.hit.sender_id] || props.hit.sender)
const mine = computed(() => isMine({ sender: props.hit.sender, senderId: props.hit.sender_id }))
const at = computed(() => ({ timestamp: new Date(props.hit.ts * 1000).toISOString() }))
</script>

<style scoped>
.room-hit {
  display: block;
  width: 100%;
  padding: 0.3125rem 0.375rem;
  border: 0;
  border-radius: 0.5rem;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.room-hit:hover {
  background: var(--v2-tab-hover);
}
.room-hit__head {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  min-width: 0;
  color: var(--kg-muted);
  font-size: var(--kt-fs-caption);
}
.room-hit__head b {
  color: var(--kg-text-2);
  font-weight: 600;
}
.room-hit__text {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  line-height: 1.45;
  overflow-wrap: anywhere;
}
</style>
