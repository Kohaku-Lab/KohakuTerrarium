<template>
  <div class="kt-v2 kt-v2-canvas reading-chat relative h-full min-h-0 flex flex-col" data-test="reading-chat">
    <p v-if="error" class="m-0 shrink-0 px-4 py-2 text-xs text-coral-shadow dark:text-coral-light" role="alert">{{ error }}</p>
    <p v-if="empty" class="flex-1 m-0 flex items-center justify-center px-4 text-center text-sm text-warm-600 dark:text-warm-400">{{ t("sessionViewer.conv.empty") }}</p>
    <p v-if="seeking" class="absolute inset-0 m-0 flex items-center justify-center kt-text-body text-warm-600 dark:text-warm-400" role="status" data-test="chat-seeking">{{ t("sessionViewer.conv.loading") }}</p>
    <ChatTranscriptSection v-if="!empty" class="kt-conversation-host kt-v2-transcript flex-1 min-h-0" :class="{ invisible: seeking }" :messages="viewport.windowMessages.value" :message-offset="viewport.windowStart.value" :total-count="viewport.messages.value.length" :previous-message="viewport.windowStart.value > 0 ? viewport.messages.value[viewport.windowStart.value - 1] : null" :partial="!!chat.tokenUsage[tabKey]?.partial" :partial-label="tt('transcript.partial')" :has-newer="!!page?.hasNewer" :newer-label="tt('transcript.newer')" :reset-required="!!page?.resetRequired" :reset-label="tt('transcript.reset')" :can-load-earlier="viewport.windowStart.value > 0 || viewport.hasOlderHistory.value" :earlier-count="viewport.windowStart.value" :earlier-label="viewport.windowStart.value ? t('chat.showEarlier', { count: viewport.windowStart.value }) : tt('transcript.earlier')" :earlier-state="viewport.earlierState.value" :earlier-status="earlierStatus" :retry-label="tt('transcript.retry')" :render-message="renderMessage" @load-earlier="viewport.loadEarlier" @reload="attempt(viewport.reloadHistory)" @scroll="viewport.handlers.onScroll" @viewport-ready="viewport.handlers.onViewportReady" @wheel="viewport.handlers.onWheel" @keydown="viewport.handlers.onKeydown" @touchstart="viewport.handlers.onTouchStart" @touchmove="viewport.handlers.onTouchMove" />
    <Teleport v-if="viewport.viewportEl.value" :to="viewport.viewportEl.value">
      <JumpToLatest :show="!empty && !viewport.isNearBottom.value" @jump="viewport.followAfterSend()" />
    </Teleport>
    <div v-if="rows.length > 1" class="kt-tap kt-v2-chrome shrink-0 h-[46px] flex items-stretch" data-test="reading-strip"><StripTabs :tabs="rows" @pick="(row) => (chat.activeTab = row.key)" /></div>
  </div>
</template>

<script setup>
import { computed, h, provide, ref, watch } from "vue"

import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { createBrowserMediaResolver, provideMediaResolver } from "@/features/chat/markdown/mediaResolver"
import { useChatStore } from "@/features/chat/store/chat"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { useLanding } from "@/features/history/viewer/useLanding"
import JumpToLatest from "@/features/session/chat/JumpToLatest.vue"
import { useTranscriptViewport } from "@/features/session/chat/useTranscriptViewport"
import { useAwayMedia } from "@/features/session/model/files/awayMedia"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { useV2T } from "@/features/session/model/v2Strings"
import StripTabs from "@/features/session/touch/StripTabs.vue"
import { isOpenPrompt } from "@/features/questions/open"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import ChatTranscriptSection from "@/features/chat/message/row/ChatTranscriptSection"

/**
 * What was said in a saved session, drawn as the chat of a phone draws it:
 * the messages, and every creature and channel in the strip below. Nothing
 * can be sent, and a question nobody answered says so. It opens at the place Find names. `scope` names the
 * chat store the messages were loaded into.
 */
const props = defineProps({ scope: { type: String, required: true } })

const { t } = useI18n()
const tt = useV2T()
const detail = useSessionDetailStore()
const chat = useChatStore(props.scope)
provide("chatStore", chat)
provideMediaResolver(createBrowserMediaResolver(() => ({ session: chat._instanceGraphId || chat._instanceId, creature: creatureNameFor(chat.activeTab, chat._rootSourceName) }), useAwayMedia()))

const tabKey = computed(() => chat.activeTab || null)
const viewport = useTranscriptViewport({ chat, tabKey, instanceId: computed(() => props.scope) })
const seeking = useLanding({ chat, tabKey, openAt: viewport.openAt, viewportEl: viewport.viewportEl, hasOlder: viewport.hasOlderHistory })
const page = computed(() => (tabKey.value ? chat.historyPageByTab?.[tabKey.value] : null))
const empty = computed(() => !!page.value?.initialized && !viewport.messages.value.length && !page.value.hasOlder)
watch(empty, (now) => now && viewport.detach())

const earlierStatus = computed(() => {
  const state = viewport.earlierState.value
  if (state === "loading") return tt(page.value?.initialized ? "transcript.earlierLoading" : "transcript.loading")
  if (state === "failed") return tt(page.value?.initialized ? "transcript.earlierFailed" : "transcript.loadFailed")
  return state === "start" ? tt("transcript.start") : ""
})

const rows = computed(() =>
  (chat.tabs || []).map((key) => {
    const channel = key.startsWith("ch:")
    return { key, kind: channel ? "channel" : "creature", name: channel ? key.slice(3) : key === "root" ? t("common.rootAgent") : detail.labelOf(key), status: "stopped", active: key === tabKey.value }
  }),
)

const error = ref("")
watch(tabKey, () => (error.value = ""))
async function attempt(work) {
  error.value = ""
  try {
    await work()
  } catch (err) {
    error.value = tt("transcript.historyFailed", { error: apiErrorDetail(err) })
  }
}

const loadingDetail = ref(false)
async function loadDetail(key) {
  loadingDetail.value = true
  await attempt(() => chat.loadHistoryRecord(tabKey.value, key))
  loadingDetail.value = false
}

function renderMessage(message, context) {
  const row = h(ChatMessage, {
    message,
    prevMessage: context.previousMessage,
    isFirst: context.isFirst,
    messageIdx: context.absoluteIndex,
    isLastAssistant: context.isLastAssistant,
    endsAnswer: context.endsAnswer,
    tabId: tabKey.value,
  })
  if (isOpenPrompt(message)) {
    return h("div", { "data-test": "reading-unanswered" }, [h("div", { inert: true, class: "reading-unanswered" }, [row]), h("p", { class: "m-0 mt-1.5 text-xs text-warm-600 dark:text-warm-400" }, t("history.unanswered"))])
  }
  const details = message._historyDetails || []
  if (!details.length) return row
  return h("div", { class: "flex flex-col" }, [...details.map((key) => h("button", { key: `history-detail:${key}`, type: "button", disabled: loadingDetail.value, class: "self-start min-h-11 border-0 bg-transparent px-0 text-sm text-iolite dark:text-iolite-light", onClick: () => loadDetail(key) }, t("sessionViewer.detail.title"))), row])
}
</script>

<style scoped src="@/features/session/chat/transcriptColumn.css"></style>
<style scoped>
.reading-chat {
  --kt-v2-read-width: 58rem;
}
.kt-v2-transcript :deep(.reading-unanswered button) {
  opacity: 0.5;
}
</style>
