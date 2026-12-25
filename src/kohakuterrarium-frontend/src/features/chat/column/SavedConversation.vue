<template>
  <div class="saved-conversation h-full min-h-0 flex flex-col" :class="isCompact ? 'kt-v2 kt-v2-canvas' : 'bg-warm-100 dark:bg-[#211F1D]'" data-test="saved-conversation">
    <SavedHead v-if="!isCompact" :rows="rows" :chat="chat" @pick="pick" />
    <div class="flex-1 min-h-0 flex flex-col" :class="{ 'mx-4 mb-4 bg-white dark:bg-warm-900 rounded-b-xl rounded-tr-xl border border-warm-200 dark:border-warm-700 border-t-0 overflow-hidden shadow-sm relative': !isCompact }">
      <div v-if="!isCompact" class="h-0.5 w-full shrink-0 bg-gradient-to-r from-iolite/30 via-taaffeite/20 to-aquamarine/30" />
      <ConversationError :conversation="conversation" class="shrink-0 px-4 py-2" />
      <ChatTranscript :conversation="conversation" :empty-title="t('sessionViewer.conv.empty')" :empty-subtitle="t('sessionViewer.conv.emptyHint')" :draw="draw" />
    </div>
    <div v-if="isCompact && rows.length > 1" class="kt-tap kt-v2-chrome shrink-0 h-[46px] flex items-stretch" data-test="saved-strip"><StripTabs :tabs="rows" @pick="pick" /></div>
  </div>
</template>

<script setup>
import { computed, h, provide } from "vue"

import ChatTranscript from "@/features/chat/column/ChatTranscript.vue"
import ConversationError from "@/features/chat/column/ConversationError.vue"
import SavedHead from "@/features/chat/column/SavedHead.vue"
import { useConversation } from "@/features/chat/column/useConversation"
import { createBrowserMediaResolver, provideMediaResolver } from "@/features/chat/markdown/mediaResolver"
import { useChatStore } from "@/features/chat/store/chat"
import { isOpenPrompt } from "@/features/questions/open"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { useAwayMedia } from "@/features/session/model/files/awayMedia"
import StripTabs from "@/features/session/touch/StripTabs.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What was said in a saved session, to read: every creature and channel as a tab,
 * over the messages on a desktop and below them on a phone. Nothing can be sent,
 * and a question nobody answered says so. `scope` names the chat store the messages
 * were loaded into, `labelOf(tab)` a creature, `homeOf(tab)` the machine it ran on.
 */
const props = defineProps({
  scope: { type: String, required: true },
  labelOf: { type: Function, default: (tab) => tab },
  homeOf: { type: Function, default: () => "" },
})

const { t } = useI18n()
const { isCompact } = useDensity()
const chat = useChatStore(props.scope)
provide("chatStore", chat)
provideMediaResolver(createBrowserMediaResolver(() => ({ session: chat._instanceGraphId || chat._instanceId, creature: creatureNameFor(chat.activeTab, chat._rootSourceName) }), useAwayMedia()))

const tabKey = computed(() => chat.activeTab || null)
const conversation = useConversation({ chat, tabKey, instanceId: computed(() => props.scope), saved: true })

const rows = computed(() =>
  (chat.tabs || []).map((key) => {
    const channel = key.startsWith("ch:")
    return {
      key,
      kind: channel ? "channel" : "creature",
      name: channel ? key.slice(3) : key === "root" ? t("common.rootAgent") : props.labelOf(key),
      home: channel || key === "root" ? "" : props.homeOf(key),
      status: "stopped",
      active: key === tabKey.value,
    }
  }),
)
const pick = (row) => (chat.activeTab = row.key)

function draw(row, message) {
  if (!isOpenPrompt(message)) return row
  return h("div", { "data-test": "saved-unanswered" }, [h("div", { inert: true, class: "saved-unanswered" }, [row]), h("p", { class: "m-0 mt-1.5 kt-text-caption text-warm-600 dark:text-warm-400" }, t("history.unanswered"))])
}
</script>

<style scoped>
.saved-conversation :deep(.saved-unanswered button) {
  opacity: 0.5;
}
</style>
