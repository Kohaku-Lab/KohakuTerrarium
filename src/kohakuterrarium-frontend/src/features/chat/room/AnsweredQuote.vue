<template>
  <RoomQuote :id="jumps ? 'answered' : ''" :quote="shown" :one-line="oneLine" @jump="$emit('jump')" />
</template>

<script setup>
import { computed, inject } from "vue"

import RoomQuote from "@/features/chat/room/RoomQuote.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { answeredWords } from "@/state/message/answered"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"

/** The message that an answer in the chat `tab` tells of; where it `jumps`, a press on it emits `jump`. */
const props = defineProps({
  quote: { type: Object, required: true },
  tab: { type: String, default: "" },
  jumps: { type: Boolean, default: false },
  oneLine: { type: Boolean, default: false },
})
defineEmits(["jump"])

const chat = inject("chatStore", null) || useChatStore()
const shown = computed(() => {
  const { by, name } = props.quote
  const text = answeredWords(props.quote)
  if (by === "creature") return { sender: creatureNameFor(props.tab, chat._rootSourceName), sender_id: "creature", text }
  return name ? { sender: name, sender_id: "person", text } : { sender: "human", text }
})
</script>
