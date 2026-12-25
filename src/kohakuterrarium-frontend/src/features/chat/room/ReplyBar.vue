<template>
  <div class="reply-bar" data-test="room-replying">
    <slot />
    <button type="button" class="reply-bar__drop" :title="t('room.dropReply')" :aria-label="t('room.dropReply')" data-test="room-drop-reply" @mousedown.prevent @click="$emit('drop')"><span class="i-carbon-close" /></button>
  </div>
</template>

<script setup>
import { useV2T } from "@/platform/i18n/sessionTexts"

/** The quote (its slot) of the message that what is being written answers, with a way to take it off (`drop`). */
defineEmits(["drop"])
const t = useV2T()
</script>

<style scoped>
.reply-bar {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}
.reply-bar > :first-child {
  flex: 1;
}
.reply-bar__drop {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 2rem;
  height: 2rem;
  border: 0;
  border-radius: 0.5rem;
  background: none;
  color: var(--kg-muted);
  cursor: pointer;
}
</style>
