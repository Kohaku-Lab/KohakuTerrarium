<template>
  <div class="saved-conversation h-full min-h-0 flex flex-col" :class="isCompact ? 'kt-v2 kt-v2-canvas' : 'bg-warm-100 dark:bg-[#211F1D]'" data-test="saved-conversation">
    <SavedHead v-if="!isCompact" :rows="rows" :chat="chat" @pick="pick" />
    <div class="relative flex-1 min-h-0 flex flex-col" :class="{ 'mx-4 mb-4 bg-white dark:bg-warm-900 rounded-b-xl rounded-tr-xl border border-warm-200 dark:border-warm-700 border-t-0 overflow-hidden shadow-sm': !isCompact }">
      <div v-if="!isCompact" class="h-0.5 w-full shrink-0 bg-gradient-to-r from-iolite/30 via-taaffeite/20 to-aquamarine/30" />
      <ConversationError :conversation="conversation" class="shrink-0 px-4 py-2" />
      <p v-if="seeking" class="absolute inset-0 m-0 flex items-center justify-center kt-text-body text-warm-600 dark:text-warm-400" role="status" data-test="chat-seeking">{{ t("sessionViewer.conv.loading") }}</p>
      <ChatTranscript :class="{ invisible: seeking }" :conversation="conversation" :empty-title="t('sessionViewer.conv.empty')" :empty-subtitle="t('sessionViewer.conv.emptyHint')" :draw="draw" />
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
import { useChatStore } from "@/features/chat/store/chat"
import { provideSavedFiles } from "@/features/history/viewer/saved/savedFiles"
import { provideSavedPearls } from "@/features/history/viewer/saved/savedPearls"
import { useLanding } from "@/features/history/viewer/useLanding"
import { isOpenPrompt } from "@/features/questions/open"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import TurnChanges from "@/features/session/chat/TurnChanges.vue"
import { endsTurn } from "@/features/session/touch/files/changes"
import StripTabs from "@/features/session/touch/StripTabs.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What was said in a saved session, to read: every creature and channel as a tab,
 * over the messages on a desktop and below them on a phone. Nothing can be sent,
 * and a question nobody answered says so. It opens at the place Find names. `scope`
 * names the chat store the messages were loaded into, `labelOf(tab)` a creature,
 * `homeOf(tab)` the machine it ran on, `folderOf(creature)` the folder it worked in.
 */
const props = defineProps({
  scope: { type: String, required: true },
  labelOf: { type: Function, default: (tab) => tab },
  homeOf: { type: Function, default: () => "" },
  folderOf: { type: Function, default: () => "" },
})

const { t } = useI18n()
const { isCompact } = useDensity()
const chat = useChatStore(props.scope)
provide("chatStore", chat)
const session = () => props.scope.replace(/^session:/, "")
const creature = () => creatureNameFor(chat.activeTab || "", chat._rootSourceName)
provideSavedFiles(
  () => ({ session: session(), creature: creature() }),
  () => props.folderOf(creature()),
)
provideSavedPearls({ session, creature, rows: () => chat.messagesByTab?.[chat.activeTab] || [] })

const tabKey = computed(() => chat.activeTab || null)
const conversation = useConversation({ chat, tabKey, instanceId: computed(() => props.scope), saved: true })
const { openAt, viewportEl, hasOlderHistory: hasOlder } = conversation.viewport
const seeking = useLanding({ chat, tabKey, openAt, viewportEl, hasOlder })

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

function draw(row, message, context) {
  const shown = isOpenPrompt(message) ? unanswered(row) : row
  const messages = conversation.viewport.messages.value
  if (!endsTurn(messages, context.absoluteIndex, false)) return shown
  return [shown, h(TurnChanges, { class: "kt-below-answer", messages, index: context.absoluteIndex, creature: creature() })]
}

function unanswered(row) {
  return h("div", { "data-test": "saved-unanswered" }, [h("div", { inert: true, class: "saved-unanswered" }, [row]), h("p", { class: "m-0 mt-1.5 kt-text-caption text-warm-600 dark:text-warm-400" }, t("history.unanswered"))])
}
</script>

<style scoped>
.saved-conversation :deep(.saved-unanswered button) {
  opacity: 0.5;
}
</style>
