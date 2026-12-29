<template>
  <div class="saved-conversation h-full min-h-0 flex flex-col" :class="isCompact ? 'kt-v2 kt-v2-canvas' : 'bg-warm-100 dark:bg-[#211F1D]'" data-test="saved-conversation">
    <SavedHead v-if="!isCompact" :rows="rows" :chat="chat" @pick="pick" />
    <div class="relative flex-1 min-h-0 flex flex-col" :class="{ 'mx-4 mb-4 bg-white dark:bg-warm-900 rounded-b-xl rounded-tr-xl border border-warm-200 dark:border-warm-700 border-t-0 overflow-hidden shadow-sm': !isCompact }">
      <div v-if="!isCompact" class="h-0.5 w-full shrink-0 bg-gradient-to-r from-iolite/30 via-taaffeite/20 to-aquamarine/30" />
      <ConversationError :conversation="conversation" class="shrink-0 px-4 py-2" />
      <p v-if="seeking || reads" class="absolute inset-0 m-0 flex items-center justify-center kt-text-body text-warm-600 dark:text-warm-400" role="status" data-test="chat-seeking">{{ t("sessionViewer.conv.loading") }}</p>
      <ChatTranscript :class="{ invisible: seeking || reads }" :conversation="conversation" :empty-title="t('sessionViewer.conv.empty')" :empty-subtitle="t('sessionViewer.conv.emptyHint')" :draw="draw" />
    </div>
    <div v-if="isCompact && rows.length > 1" class="kt-tap kt-v2-chrome shrink-0 h-[46px] flex items-stretch" data-test="saved-strip"><StripTabs :tabs="rows" @pick="pick" /></div>
  </div>
</template>

<script setup>
import { computed, h, provide } from "vue"

import ChatTranscript from "@/features/chat/column/ChatTranscript.vue"
import ConversationError from "@/features/chat/column/ConversationError.vue"
import SavedHead from "@/features/history/viewer/SavedHead.vue"
import { endedTurns } from "@/features/chat/column/endedTurns"
import { useConversation } from "@/features/chat/column/useConversation"
import { GO_TO_ANSWERED } from "@/features/chat/message/messageActions"
import { useChatStore } from "@/features/chat/store/chat"
import { provideSavedFiles } from "@/features/history/viewer/saved/savedFiles"
import { provideSavedPearls } from "@/features/history/viewer/saved/savedPearls"
import { provideLookByName } from "@/features/looks/figure/lookByName"
import { useGemsStore } from "@/state/gems/gems"
import { useLanding } from "@/features/history/viewer/useLanding"
import { isOpenPrompt } from "@/features/questions/open"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import TurnChanges from "@/features/chat/changes/TurnChanges.vue"
import StripTabs from "@/features/chat/who/StripTabs.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What was said in a saved session, to read: every creature and channel as a tab,
 * over the messages on a desktop and below them on a phone. Nothing can be sent,
 * and a question nobody answered says so. It opens at the place Find names. `scope`
 * names the chat store the messages were loaded into, `reads` tells that those of
 * the open tab are on their way, `labelOf(tab)` a creature,
 * `homeOf(tab)` the machine it ran on, `folderOf(creature)` the folder it worked in,
 * `lookOf(creature)` the picture it had. In a running session `works(creature)` tells who
 * is at work, and its open questions wait for their answer in the chat.
 */
const props = defineProps({
  scope: { type: String, required: true },
  labelOf: { type: Function, default: (tab) => tab },
  homeOf: { type: Function, default: () => "" },
  folderOf: { type: Function, default: () => "" },
  lookOf: { type: Function, default: () => "" },
  works: { type: Function, default: null },
  reads: { type: Boolean, default: false },
})

const { t } = useI18n()
const { isCompact } = useDensity()
const chat = useChatStore(props.scope)
provide("chatStore", chat)
const gems = useGemsStore()
// A Gems that wrote there was no creature of the session.
provideLookByName((name) => props.lookOf(name) || gems.gems.find((one) => one.name === name)?.look || "")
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
provide(GO_TO_ANSWERED, (answered) => (chat.landing = { tab: chat.activeTab, answered }))
const seeking = useLanding({ chat, tabKey, openAt, viewportEl, hasOlder })

const rows = computed(() =>
  (chat.tabs || []).map((key) => {
    const channel = key.startsWith("ch:")
    return {
      key,
      kind: channel ? "channel" : "creature",
      name: channel ? key.slice(3) : key === "root" ? t("common.rootAgent") : props.labelOf(key),
      creature: channel ? null : { look: props.lookOf(creatureNameFor(key, chat._rootSourceName)) },
      home: channel || key === "root" ? "" : props.homeOf(key),
      status: !props.works ? "stopped" : !channel && props.works(creatureNameFor(key, chat._rootSourceName)) ? "running" : "idle",
      active: key === tabKey.value,
    }
  }),
)
const pick = (row) => (chat.activeTab = row.key)

const turnEndedBy = endedTurns(conversation.viewport.messages)
function draw(row, message, { lastMessage }) {
  const shown = isOpenPrompt(message) ? unanswered(row, message) : row
  const turn = turnEndedBy(lastMessage)
  if (!turn) return shown
  return [shown, h(TurnChanges, { class: "kt-below-answer", messages: turn, index: turn.length - 1, creature: creature() })]
}

function unanswered(row, message) {
  // A card says by itself that it waits.
  const waits = message.uiEventType === "card" ? "" : t("question.reading")
  const said = props.works ? waits : t("history.unanswered")
  return h("div", { "data-test": "saved-unanswered" }, [h("div", { inert: true, class: "saved-unanswered" }, [row]), said && h("p", { class: "m-0 mt-1.5 kt-text-caption text-warm-600 dark:text-warm-400" }, said)])
}
</script>

<style scoped>
.saved-conversation :deep(.saved-unanswered button) {
  opacity: 0.5;
}
</style>
