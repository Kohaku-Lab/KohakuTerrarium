<template>
  <RoomMessage v-if="message.role === 'channel'" :message="message" :prev-message="prevMessage" :site="homeNode" />
  <MessageRow v-else :message="message" :prev-message="prevMessage" :is-first="isFirst" :message-idx="messageIdx" :is-last-assistant="isLastAssistant" :ends-answer="endsAnswer" :tab-id="tabId" />
</template>

<script setup>
import { computed, inject } from "vue"

import { provideMessageActions } from "@/features/chat/message/messageActions"
import MessageRow from "@/features/chat/message/row/MessageRow.vue"
import { DROPPED_REFERENCE } from "@/features/chat/message/messageActions"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { useChatStore } from "@/features/chat/store/chat"
import RoomMessage from "@/features/room/message/RoomMessage.vue"
import { useInstancesStore } from "@/features/shell/store/instances"
import { attachmentSaver } from "@/features/chat/composer/attachmentSaver"

const props = defineProps({
  message: { type: Object, required: true },
  prevMessage: { type: Object, default: null },
  isFirst: { type: Boolean, default: false },
  messageIdx: { type: Number, default: null },
  isLastAssistant: { type: Boolean, default: false },
  endsAnswer: { type: Boolean, default: true },
  tabId: { type: String, default: "" },
})

// What the message row takes from the page around it. The rows of a channel are the room's own.
const instances = useInstancesStore()
const chat = inject("chatStore", null) || useChatStore()
provideMessageActions({
  markdownOrigin: pageOrigin(),
  saverFor: (tab) => attachmentSaver(chat, tab),
  droppedReference: inject(DROPPED_REFERENCE, null),
})

// The machine of a creature that wrote to a channel, "" for one that is not here now.
const homeNode = computed(() => {
  const inst = instances.current
  if (props.message.role !== "channel" || !props.message.senderId || !inst) return ""
  const c = (inst.creatures || []).find((c) => c.name === props.message.sender)
  return c ? c.home_node || inst.home_node || "_host" : ""
})
</script>
