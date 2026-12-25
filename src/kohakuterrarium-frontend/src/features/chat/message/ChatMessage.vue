<template>
  <RoomMessage v-if="message.role === 'channel'" :message="message" :prev-message="prevMessage" :site="homeNode" />
  <MessageRow v-else :role="writer ? 'article' : 'none'" :aria-label="writer" :message="message" :prev-message="prevMessage" :is-first="isFirst" :message-idx="messageIdx" :is-last-assistant="isLastAssistant" :ends-answer="endsAnswer" :tab-id="tabId" />
</template>

<script setup>
import { computed, inject } from "vue"

import { provideMessageActions } from "@/features/chat/message/messageActions"
import { askerOf } from "@/features/chat/message/row/asker"
import MessageRow from "@/features/chat/message/row/MessageRow.vue"
import { DROPPED_REFERENCE } from "@/features/chat/message/messageActions"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { useChatStore } from "@/features/chat/store/chat"
import RoomMessage from "@/features/room/message/RoomMessage.vue"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useI18n } from "@/platform/i18n/i18n"
import { attachmentSaver } from "@/features/chat/composer/attachmentSaver"

const props = defineProps({
  message: { type: Object, required: true },
  prevMessage: { type: Object, default: null },
  isFirst: { type: Boolean, default: false },
  // Its place in the conversation, or what tells it.
  messageIdx: { type: [Number, Function], default: null },
  isLastAssistant: { type: Boolean, default: false },
  endsAnswer: { type: Boolean, default: true },
  tabId: { type: String, default: "" },
})

// What the message row takes from the page around it. The rows of a channel are the room's own.
const { t } = useI18n()
const instances = useInstancesStore()
const chat = inject("chatStore", null) || useChatStore()
provideMessageActions({
  markdownOrigin: pageOrigin(),
  saverFor: (tab) => attachmentSaver(chat, tab),
  droppedReference: inject(DROPPED_REFERENCE, null),
})

// Who wrote it, so that a screen reader can go from message to message.
const writer = computed(() => {
  if (props.message.role === "user") return askerOf(props.message, t)
  return props.message.role === "assistant" ? creatureNameFor(props.tabId, chat._rootSourceName) : null
})

// The machine of a creature that wrote to a channel, "" for one that is not here now.
const homeNode = computed(() => {
  const inst = instances.current
  if (props.message.role !== "channel" || !props.message.senderId || !inst) return ""
  const c = (inst.creatures || []).find((c) => c.name === props.message.sender)
  return c ? c.home_node || inst.home_node || "_host" : ""
})
</script>
