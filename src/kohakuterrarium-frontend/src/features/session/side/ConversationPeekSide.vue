<template>
  <div class="h-full flex flex-col min-h-0" data-test="v2-side-peek">
    <div class="shrink-0 flex items-center gap-2 px-3 h-9 border-b kt-v2-line kt-text-caption">
      <span v-if="isChannel" class="text-aquamarine font-semibold">#</span>
      <span v-else class="i-carbon-bot text-warm-400" />
      <span class="font-medium text-warm-700 dark:text-warm-200 truncate">{{ label }}</span>
      <span class="flex-1" />
      <button class="h-6 px-2 rounded kt-text-body text-iolite hover:bg-iolite/10" @click="openInChat">{{ t("side.peek.open") }}</button>
    </div>
    <ConversationError :conversation="conversation" class="shrink-0 px-3 py-2" />
    <ChatTranscript :conversation="conversation" narrow :empty-title="t('side.peek.empty')" :draw="(row, message) => withSenderFiles(message, row)" />
  </div>
</template>

<script setup>
import { computed, onUnmounted, provide, watch } from "vue"

import ChatTranscript from "@/features/chat/column/ChatTranscript.vue"
import ConversationError from "@/features/chat/column/ConversationError.vue"
import { useConversation } from "@/features/chat/column/useConversation"
import { CREATURE_NAMES_KEY, SENDER_SCOPE_KEY } from "@/features/chat/message/row/senderScope"
import { creatureNames } from "@/features/session/model/creatureNames"
import { tabLabel } from "@/features/session/model/creatureKeys"
import { SenderFiles, fileScope, provideConversationFiles, withSenderFiles } from "@/features/session/model/files/conversationFiles"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"
import { useStickerMarks } from "@/features/stickers/useStickerMarks"
import { provideSessionScreens } from "@/features/session/side/screen/sessionScreens"

/** Another conversation (`payload.key`, a creature or `ch:<name>`) to read beside the chat. */
const props = defineProps({ payload: { type: Object, default: () => ({}) } })

const ctx = useSessionV2()
const t = useV2T()
provide("chatStore", ctx.chat)
useStickerMarks()
provide(SENDER_SCOPE_KEY, SenderFiles)
provide(
  CREATURE_NAMES_KEY,
  computed(() => creatureNames(ctx.instance.value)),
)

const key = computed(() => props.payload.key || "")
provideConversationFiles(ctx, () => key.value, { inSide: true })
provideSessionScreens(ctx, () => fileScope(ctx, key.value).creature)
const isChannel = computed(() => key.value.startsWith("ch:"))
const label = computed(() => (isChannel.value ? key.value.slice(3) : tabLabel(key.value, ctx.chat._rootSourceName)))
const conversation = useConversation({ chat: ctx.chat, tabKey: computed(() => key.value || null), instanceId: computed(() => `peek:${ctx.sessionId.value}`) })

let ends = null
watch(
  key,
  (shown) => {
    ends?.()
    ends = shown ? ctx.chat.showTab(shown) : null
  },
  { immediate: true },
)
onUnmounted(() => ends?.())

function openInChat() {
  ctx.chat.openTab(key.value)
  ctx.closeSide()
  ctx.setTab("chat")
}
</script>
