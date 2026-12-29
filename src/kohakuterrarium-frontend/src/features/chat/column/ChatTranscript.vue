<template>
  <ChatTranscriptSection v-bind="$attrs" class="kt-conversation-host kt-v2-transcript flex-1 min-h-0" :class="{ 'kt-v2-transcript--narrow': narrow, 'kt-v2-transcript--room': isRoom, 'kt-v2-transcript--phone-room': isRoom && isCompact }" :messages="viewport.windowMessages.value" :message-offset="viewport.windowStart.value" :total-count="viewport.messages.value.length" :previous-message="viewport.windowStart.value > 0 ? viewport.messages.value[viewport.windowStart.value - 1] : null" :empty-title="emptyTitle || it('chat.noMessagesYet')" :empty-subtitle="emptySubtitle" :processing="processing && viewport.atEnd.value" :processing-label="processingLabel" :processing-actions="processingActions" :processing-still="processingStill" :processing-quiet="processingQuiet" :reconnecting="reconnecting" :reconnect-label="it('chat.disconnected')" :partial="!!chat.tokenUsage?.[tabKey]?.partial" :partial-label="t('transcript.partial')" :has-newer="!!page?.hasNewer" :newer-label="t('transcript.newer')" :reset-required="conversation.resetRequired.value" :reset-label="t('transcript.reset')" :can-load-earlier="conversation.canLoadEarlier.value" :earlier-count="viewport.windowStart.value" :earlier-label="viewport.windowStart.value ? it('chat.showEarlier', { count: viewport.windowStart.value }) : t('transcript.earlier')" :earlier-state="conversation.earlierState.value" :earlier-status="conversation.earlierStatus.value" :retry-label="t('transcript.retry')" :render-message="renderMessage" @load-earlier="viewport.loadEarlier" @reload="conversation.reload" @scroll="viewport.handlers.onScroll" @viewport-ready="viewport.handlers.onViewportReady" @wheel="viewport.handlers.onWheel" @keydown="viewport.handlers.onKeydown" @touchstart="viewport.handlers.onTouchStart" @touchmove="viewport.handlers.onTouchMove">
    <template v-if="$slots.end && viewport.atEnd.value && !page?.hasNewer" #end><slot name="end" /></template>
  </ChatTranscriptSection>
  <Teleport v-if="viewport.viewportEl.value" :to="viewport.viewportEl.value">
    <slot name="over"><JumpToLatest :show="viewport.messages.value.length > 0 && !viewport.isNearBottom.value && !viewport.seesEnd.value" @jump="conversation.jumpToLatest" /></slot>
  </Teleport>
</template>

<script setup>
import { computed, h } from "vue"

import JumpToLatest from "@/features/chat/column/JumpToLatest.vue"
import { beginsAnswer, startsTurn } from "@/features/chat/message/answers"
import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import ChatTranscriptSection from "@/features/chat/message/row/ChatTranscriptSection"
import { useSpeaker } from "@/features/chat/message/talk/speaker"
import SpeakerLine from "@/features/chat/message/talk/SpeakerLine.vue"
import { useMathAhead } from "@/features/chat/transcript/mathAhead"
import { perMessage, placesIn } from "@/features/chat/transcript/places"
import { useDensity } from "@/platform/device/useDensity"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The messages of a conversation (`useConversation`), wherever one is read: in one
 * centered reading column, or as wide as its place when `narrow`. `draw(row, message,
 * context)` may give a row another form, or a list of the row and what belongs below it.
 * The slot `end` follows the newest message; `over` lies in the scrolling element, in
 * place of the button to the newest message.
 */
defineOptions({ inheritAttrs: false })
const props = defineProps({
  conversation: { type: Object, required: true },
  narrow: { type: Boolean, default: false },
  emptyTitle: { type: String, default: "" },
  emptySubtitle: { type: String, default: "" },
  processing: { type: Boolean, default: false },
  processingLabel: { type: String, default: "" },
  processingActions: { type: Array, default: () => [] },
  processingStill: { type: Boolean, default: false },
  processingQuiet: { type: Boolean, default: false },
  reconnecting: { type: Boolean, default: false },
  draw: { type: Function, default: (row) => row },
})

const { t: it } = useI18n()
const t = useV2T()
const { chat, viewport } = props.conversation
const tabKey = computed(() => props.conversation.tabKey.value)
const isRoom = computed(() => !!tabKey.value?.startsWith("ch:"))
const { isCompact } = useDensity()
const page = computed(() => props.conversation.page.value)
useMathAhead(viewport.messages)
const placeOf = placesIn(viewport.messages)

// The last answer is one only when it is finished.
const writing = computed(() => viewport.processing.value && chat.viewsRunningBranch(tabKey.value))
const lastTurnAt = computed(() => viewport.messages.value.findLastIndex(startsTurn))
const isWritten = perMessage((message) => !writing.value || placeOf(message) < lastTurnAt.value)

const detailButton = (key) =>
  h(
    "button",
    {
      key: `history-detail:${key}`,
      type: "button",
      "data-history-detail": key,
      disabled: props.conversation.detailPending.value !== null,
      class: "self-start kt-text-caption text-iolite hover:underline kt-tap-around",
      onClick: () => props.conversation.loadDetail(key),
    },
    it("sessionViewer.detail.title"),
  )

// Where a message stands changes with every page put above it; its row asks only when it has to know.
const askers = new WeakMap()
function askPlace(message) {
  if (!askers.has(message)) askers.set(message, () => placeOf(message))
  return askers.get(message)
}

const speaker = useSpeaker()
const isNamed = (message) => Boolean(speaker?.value) && beginsAnswer(viewport.messages.value, placeOf(message))

function renderMessage(message, context) {
  const row = h(ChatMessage, {
    key: "row",
    message,
    prevMessage: context.previousMessage,
    isFirst: context.isFirst,
    messageIdx: askPlace(message),
    isLastAssistant: context.isLastAssistant,
    endsAnswer: context.endsAnswer && isWritten(message),
    tabId: tabKey.value,
  })
  const drawn = props.draw(row, message, context)
  if (drawn.props?.hidden) return drawn
  const details = message._historyDetails || []
  // An answer has its box from the start: what comes below it at the end draws nothing of it anew.
  if (!details.length && !Array.isArray(drawn) && message.role !== "assistant") return drawn
  const named = isNamed(message) ? [h(SpeakerLine, { key: "speaker", speaker: speaker.value })] : []
  return h("div", { class: "flex flex-col" }, [...details.map(detailButton), ...named, ...[drawn].flat()])
}
</script>

<style scoped src="./transcriptColumn.css"></style>
