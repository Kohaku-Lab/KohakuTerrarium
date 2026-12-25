<template>
  <div class="h-full flex flex-col bg-warm-100 dark:bg-[#211F1D]">
    <div :aria-label="t('touch.session.conversations')" role="tablist" class="flex items-end gap-0 px-4 pt-2 shrink-0 min-w-0">
      <div ref="strip" class="flex items-end overflow-x-auto scrollbar-none min-w-0" @wheel="wheelAlong">
        <div v-for="tab in chat.tabs" :key="tab" role="tab" tabindex="0" :aria-selected="viewActiveTab === tab" class="relative flex items-center gap-1.5 px-3.5 py-2 kt-text-body font-medium cursor-pointer select-none rounded-t-lg -mb-px transition-colors shrink-0" :class="[isCompact ? 'min-h-11' : '', viewActiveTab === tab ? 'bg-white dark:bg-warm-900 text-warm-800 dark:text-warm-200 border border-warm-200 dark:border-warm-700 border-b-white dark:border-b-warm-900 z-10' : `${isCompact ? 'text-warm-600 dark:text-warm-400' : 'text-warm-400 dark:text-warm-500'} hover:text-warm-600 dark:hover:text-warm-400 border border-transparent`]" @click="chat.setActiveTab(tab)" @keydown.enter="chat.setActiveTab(tab)" @keydown.space.prevent="chat.setActiveTab(tab)" @dragover.prevent @drop.prevent.stop>
          <template v-if="tab === 'root'">
            <span class="w-2 h-2 rounded-full bg-amber shrink-0" />
            <span>{{ t("common.rootAgent") }}</span>
          </template>
          <template v-else-if="tab.startsWith('ch:')">
            <span class="text-aquamarine-shadow dark:text-aquamarine-light font-bold shrink-0">&rarr;</span>
            <span>{{ tab.slice(3) }}</span>
            <span v-if="chat.unreadCounts[tab]" class="ml-1 px-1.5 py-0.5 rounded-full bg-amber-shadow text-white kt-text-micro font-bold leading-none">{{ chat.unreadCounts[tab] }}</span>
          </template>
          <template v-else>
            <StatusDot :status="getCreatureStatus(tab)" />
            <span>{{ labelOf(tab) }}</span>
            <SiteChip v-if="getCreatureHomeNode(tab)" :node-id="getCreatureHomeNode(tab)" />
          </template>
        </div>
      </div>

      <div class="flex items-center gap-2 px-2 py-2 -mb-px kt-text-micro text-warm-400 font-mono">
        <template v-if="viewModelDisplay">
          <span class="text-warm-500" :title="viewModelDisplay">{{ nameOfModel(viewModelDisplay) }}</span>
          <span v-if="activeTokens > 0" class="text-warm-300 dark:text-warm-600">|</span>
        </template>
        <template v-if="activeTokens > 0">
          <span class="i-carbon-meter text-amber" />
          <span data-test="chat-tokens">{{ tokenWords({ in: activeUsage.prompt, cached: activeUsage.cached, out: activeUsage.completion }) }}</span>
        </template>
        <template v-if="viewModelInfo.compactThreshold > 0 && activeUsage.prompt > 0">
          <span class="text-warm-300 dark:text-warm-600">|</span>
          <span :class="contextPct >= 80 ? 'text-coral' : contextPct >= 60 ? 'text-amber' : ''" :title="t('chat.contextTitle', { current: formatTokens(activeUsage.lastPrompt || 0), limit: formatTokens(viewModelInfo.compactThreshold) })">{{ t("common.context") }}: {{ contextPct }}%</span>
        </template>
      </div>

      <div class="flex-1 border-b border-b-warm-200 dark:border-b-warm-700" />
    </div>

    <div class="flex-1 mx-4 mb-4 bg-white dark:bg-warm-900 rounded-b-xl rounded-tr-xl border border-warm-200 dark:border-warm-700 border-t-0 overflow-hidden flex flex-col shadow-sm relative">
      <div class="h-0.5 w-full bg-gradient-to-r from-iolite/30 via-taaffeite/20 to-aquamarine/30" />

      <p v-if="seeking" class="absolute inset-0 m-0 flex items-center justify-center kt-text-body text-secondary" role="status" data-test="chat-seeking">{{ t("sessionViewer.conv.loading") }}</p>
      <ChatTranscriptSection class="kt-conversation-host" :class="{ invisible: seeking }" :messages="windowMessages" :message-offset="windowStart" :total-count="viewMessages.length" :previous-message="windowStart > 0 ? viewMessages[windowStart - 1] : null" :empty-title="resolvedEmptyTitle" :empty-subtitle="resolvedEmptySubtitle" :partial="!!chat.tokenUsage[viewActiveTab]?.partial" :partial-label="historyPartialLabel" :has-newer="!!chat.historyPageByTab[viewActiveTab]?.hasNewer" :newer-label="historyNewerLabel" :reset-required="!!chat.historyPageByTab[viewActiveTab]?.resetRequired" :reset-label="t('common.refresh')" :can-load-earlier="windowStart > 0 || hasOlderHistory" :earlier-count="windowStart" :earlier-label="windowStart ? t('chat.showEarlier', { count: windowStart }) : t('sessionViewer.trace.turn.loadMore')" :render-message="renderTranscriptMessage" @load-earlier="loadEarlierMessages" @reload="reloadHistoryPage" @scroll="onMessagesScroll" @viewport-ready="onTranscriptViewportReady" @wheel="onMessagesWheel" @keydown="onMessagesKeydown" @touchstart="onMessagesTouchStart" @touchmove="onMessagesTouchMove" />
    </div>
  </div>
</template>

<script setup>
import { h, inject, onActivated, onDeactivated, provide } from "vue"

import StatusDot from "@/design/StatusDot.vue"
import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import ChatTranscriptSection from "@/features/chat/message/row/ChatTranscriptSection"
import { chatViewState, isTailRenderBudgetFull, useChatRenderWindow, CHAT_RENDER_EXPAND_MESSAGE_LIMIT, CHAT_RENDER_EXPAND_UNIT_BUDGET, CHAT_RENDER_MESSAGE_LIMIT, CHAT_RENDER_UNIT_BUDGET } from "@/features/chat/transcript/chatRenderWindow"
import { createChatHistoryExpander, captureSemanticAnchor, CHAT_AUTO_EXPAND_TOP_PX, EMPTY_BATCH } from "@/features/chat/transcript/chatHistoryExpand"
import { createChatScrollScheduler } from "@/features/chat/transcript/chatScrollScheduler"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useLanding } from "@/features/history/viewer/useLanding"
import { createRowsAround, placeOf } from "@/features/session/chat/rowsAround"
import { captureReadingAnchor } from "@/features/chat/transcript/readingAnchor"
import { isUpKey, isWriting } from "@/features/session/chat/readerGesture"
import { useAwayMedia } from "@/features/session/model/files/awayMedia"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { createBrowserMediaResolver, provideMediaResolver } from "@/features/chat/markdown/mediaResolver"
import { useChatStore } from "@/features/chat/store/chat"
import { wheelAlong } from "@/design/dom/wheelAlong"
import { formatTokens } from "@/design/format/usage"
import { useTokenWords } from "@/platform/cost/tokenWords"
import { useI18n } from "@/platform/i18n/i18n"

/** A saved conversation to read, with a tab for each creature and channel; the open session's is `ChatColumn`. It opens at the place Find names. */
const props = defineProps({
  instance: { type: Object, required: true },
  emptyTitle: { type: String, default: "" },
  emptySubtitle: { type: String, default: "" },
  // What the reader sees for the tab of a creature.
  labelOf: { type: Function, default: (tab) => tab },
})

const injectedChat = inject("chatStore", null)
const chat = injectedChat || useChatStore(props.instance?.id || props.instance?.graph_id || undefined)
provide("chatStore", chat)
provideMediaResolver(createBrowserMediaResolver(() => ({ session: chat._instanceGraphId || chat._instanceId, creature: creatureNameFor(chat.activeTab, chat._rootSourceName) }), useAwayMedia()))
const { t } = useI18n()
const tokenWords = useTokenWords()
const { isCompact } = useDensity()
const messagesEl = ref(null)
const viewActiveTab = computed(() => chat.activeTab)
const strip = ref(null)
watch(viewActiveTab, () => strip.value?.querySelector("[aria-selected=true]")?.scrollIntoView?.({ block: "nearest", inline: "nearest" }), { flush: "post" })
const viewInstanceId = computed(() => props.instance?.id || chat._instanceId || null)
const scrollScope = computed(() => ({
  instanceId: viewInstanceId.value,
  tab: viewActiveTab.value,
}))
const viewMessages = computed(() => {
  const t = viewActiveTab.value
  return t ? chat.messagesByTab[t] || [] : []
})
const viewModelInfo = computed(() => {
  const t = viewActiveTab.value
  const info = (t && chat.modelByTab[t]) || {}
  return {
    model: info.model || chat.sessionInfo.model || "",
    llmName: info.llmName || chat.sessionInfo.llmName || "",
    maxContext: info.maxContext || chat.sessionInfo.maxContext || 0,
    compactThreshold: info.compactThreshold || chat.sessionInfo.compactThreshold || 0,
  }
})
const nameOfModel = useModelNames()
const viewModelDisplay = computed(() => viewModelInfo.value.llmName || viewModelInfo.value.model || "")
const activeUsage = computed(() => {
  const tab = viewActiveTab.value
  if (!tab) return { prompt: 0, completion: 0, total: 0 }
  return chat.tokenUsage[tab] || { prompt: 0, completion: 0, total: 0 }
})

const activeTokens = computed(() => activeUsage.value.total)
const contextPct = computed(() => {
  const threshold = viewModelInfo.value.compactThreshold
  const lastPrompt = activeUsage.value.lastPrompt || 0
  if (!threshold || !lastPrompt) return 0
  return Math.round((lastPrompt / threshold) * 100)
})

const resolvedEmptyTitle = computed(() => props.emptyTitle || t("chat.noMessagesYet"))
const resolvedEmptySubtitle = computed(() => props.emptySubtitle || t("chat.getStarted"))

function onTranscriptViewportReady(viewport) {
  messagesEl.value = viewport
  viewport.classList.add("chat-messages-viewport")
}

function renderTranscriptMessage(message, context) {
  const children = []
  for (const key of message._historyDetails || []) {
    children.push(
      h(
        "button",
        {
          key: `history-detail:${key}`,
          "data-history-detail": key,
          disabled: historyDetailPending.value !== null,
          class: "self-start kt-text-caption text-iolite hover:underline",
          onClick: () => loadHistoryDetail(key),
        },
        t("sessionViewer.detail.title"),
      ),
    )
  }
  children.push(
    h(ChatMessage, {
      message,
      prevMessage: context.previousMessage,
      isFirst: context.isFirst,
      messageIdx: context.absoluteIndex,
      isLastAssistant: context.isLastAssistant,
      endsAnswer: context.endsAnswer,
      tabId: viewActiveTab.value,
    }),
  )
  // Preserve the rendered message as the row root (identity/key attrs and
  // events must land on it); only wrap when history-detail controls are
  // attached so the paging row selector keeps the message as its target.
  if (children.length === 1) return children[0]
  return h("div", { class: "flex flex-col" }, children)
}

function getCreatureStatus(name) {
  const creature = props.instance.creatures.find((c) => c.name === name)
  return creature?.status || "idle"
}

function getCreatureHomeNode(name) {
  const creature = props.instance.creatures.find((c) => c.name === name)
  return creature?.home_node || props.instance?.home_node || ""
}

const isNearBottom = ref(true)
const forceScrollOnNextMessageUpdate = ref(true)
const { places, scrollPositions, windowStarts } = chatViewState(chat)

function getScrollKey(instanceId = props.instance?.id || chat._instanceId, tab = viewActiveTab.value) {
  if (!instanceId || !tab) return ""
  return `${instanceId}:${tab}`
}

// Live tail is selected by an estimated render-unit budget. An explicit
// start marks history-reading mode: its top stays fixed while the open
// end keeps newly arriving messages reachable.
// A monotonically-increasing reading epoch invalidates a pending page
// fetch when the reading intent changes: return-to-tail, scope switch, or
// unmount. The store's source already fences request data by
// source-key/instance/mutation generation; this guards the viewport
// continuation (no stale scroll/replay) against those same transitions.
let readingEpoch = 0
const rows = useChatRenderWindow(viewMessages, () => getScrollKey(), windowStarts)
const { enterHistoryAt, expandHistory, isHistoryMode, leaveHistory: _leaveHistory, restoreHistory, windowMessages, windowStart } = rows
const leaveHistory = () => {
  readingEpoch += 1
  historyExpander.cancelIdleExpand()
  _leaveHistory()
}

const historyPartialLabel = computed(() => `${viewActiveTab.value} \u2014 Loaded history / partial statistics (including loaded sub-agent usage)`)
const historyNewerLabel = computed(() => `Newer messages pending \u2014 ${t("common.refresh")}`)

const hasOlderHistory = computed(() => {
  const tab = viewActiveTab.value
  return tab ? !!chat.historyPageByTab?.[tab]?.hasOlder : false
})

// The single shared viewport/history coordinator. The "show earlier"
// button (manual) and continuous upward scrolling (automatic) both run
// through one expansion transaction: consume local unrendered rows first,
// fetch an older raw page only when those are exhausted. A scope switch,
// return-to-tail, or unmount invalidates the continuation.
let isPanelDisposed = false
const historyExpander = createChatHistoryExpander({
  initialFill: {
    owner: () => chat,
    generation: () => chat._instanceGeneration,
    key: () => viewActiveTab.value,
    ready: () => !!messagesEl.value && !!chat.historyPageByTab?.[viewActiveTab.value]?.historyId,
    atTail: () => isNearBottom.value && !isHistoryMode.value,
    needsMore: () => {
      const state = chat.historyPageByTab?.[viewActiveTab.value]
      return state?.hasOlder && !state.pending && !state.hasNewer && chat._controllerForTab(viewActiveTab.value)?.isCurrent() && !isTailRenderBudgetFull(viewMessages.value)
    },
    prefetch: () => chat.prefetchOlderHistory(viewActiveTab.value),
    materialize: () => chat.materializeOlderHistory(viewActiveTab.value),
    scroll: () => scrollToBottom(),
  },
  onCompensated: () => {
    lastObservedScrollTop = messagesEl.value?.scrollTop || 0
  },
  canExpand: () => isHistoryMode.value && (windowStart.value > 0 || hasOlderHistory.value),
  expand: async (step, { idle = false } = {}) => {
    const tab = viewActiveTab.value
    if (!tab) return false
    // Local unrendered rows exist: expand the render window, no fetch.
    if (windowStart.value > 0) {
      expandHistory(step)
      return true
    }
    // Local unrendered rows exhausted: fetch/cache an older page only when
    // the source reports older data. The store fetches/caches but does not
    // replay or touch the DOM until the synchronous materialize.
    if (!hasOlderHistory.value) return false
    const context = getScrollKey()
    const epoch = readingEpoch
    const prefetched = await chat.prefetchOlderHistory(tab)
    // Validate scope/reading intent before the synchronous apply: a valid
    // cache response does not authorize a stale scroll/replay. Returning to
    // the tail (leaveHistory), a scope switch, or an unmount all bump the
    // reading epoch and must discard this continuation.
    if (isPanelDisposed || readingEpoch !== epoch || getScrollKey() !== context || prefetched?.discarded || idle) return false
    const anchor = captureSemanticAnchor(
      () => messagesEl.value,
      () => viewMessages.value,
    )
    const shownBefore = viewMessages.value.length
    const applied = chat.materializeOlderHistory(tab, () => enterHistoryAt(windowStart.value))
    if (!applied?.applied) return false
    expandHistory(step)
    if (viewMessages.value.length === shownBefore) return EMPTY_BATCH
    return anchor || true
  },
  getViewportEl: () => messagesEl.value,
  getMessages: () => viewMessages.value,
  getContext: () => `${getScrollKey()}:${readingEpoch}`,
  autoStep: { unitBudget: CHAT_RENDER_EXPAND_UNIT_BUDGET, messageLimit: CHAT_RENDER_EXPAND_MESSAGE_LIMIT },
  manualStep: { unitBudget: CHAT_RENDER_UNIT_BUDGET, messageLimit: CHAT_RENDER_MESSAGE_LIMIT },
})

async function loadEarlierMessages() {
  await historyExpander.expandManual()
}

async function reloadHistoryPage() {
  historyExpander.cancelInitialFill(true)
  try {
    if (chat.historyPageByTab[viewActiveTab.value]?.hasNewer) await chat.refreshHistoryHead(viewActiveTab.value)
    else await chat.initHistoryPage(viewActiveTab.value)
  } catch (error) {
    historyDetailError.value = error.message
  }
}

const historyDetailPending = ref(null)
const historyDetailError = ref("")
async function loadHistoryDetail(key) {
  if (historyDetailPending.value !== null) return
  const context = getScrollKey()
  historyDetailPending.value = key
  historyDetailError.value = ""
  try {
    const result = await chat.loadHistoryRecord(viewActiveTab.value, key)
    if (!result.applied && context === getScrollKey()) historyDetailError.value = t("common.refresh")
  } catch (error) {
    if (context === getScrollKey()) historyDetailError.value = error?.response?.data?.detail || error.message || t("common.status.error")
  } finally {
    historyDetailPending.value = null
  }
}

let lastObservedScrollTop = 0
// The rows mounted around a place above the end, which follow the reader down to it.
const around = createRowsAround({
  messages: viewMessages,
  rows,
  view: () => (isHistoryMode.value ? messagesEl.value : null),
  end: (el) => el.scrollHeight,
  ahead: () => 2 * (messagesEl.value?.clientHeight || 0),
  slow: () => false,
  moved: (el) => (lastObservedScrollTop = el.scrollTop),
  idle: { run: (work) => setTimeout(work, 50), stop: clearTimeout },
})
// A panel that is kept while another tab is shown has no size and no offset.
let shown = true
function updateNearBottom() {
  const el = messagesEl.value
  if (!el || !shown) return
  isNearBottom.value = !around.hidesEnd() && el.scrollHeight - el.scrollTop - el.clientHeight < 80
  lastObservedScrollTop = el.scrollTop
}

function saveScrollPosition(instanceId = props.instance?.id || chat._instanceId, tab = viewActiveTab.value) {
  const el = messagesEl.value
  const key = getScrollKey(instanceId, tab)
  if (!el || !key || !shown) return
  const place = isHistoryMode.value ? placeOf(el, captureReadingAnchor(el)) : null
  if (place) places.set(key, place)
  else places.delete(key)
  // A reader following the tail comes back to the tail, not to an offset the conversation has outgrown.
  if (isNearBottom.value && !isHistoryMode.value) scrollPositions.delete(key)
  else scrollPositions.set(key, el.scrollTop)
}

/** Mount the rows a reader left this conversation at, or those of its end. */
function restoreRows(key) {
  restoreHistory(key)
  const at = isHistoryMode.value ? around.indexOf(places.get(key)?.id) : -1
  if (at >= 0) around.showAround(at)
}

async function settleAt(place) {
  const context = getScrollKey()
  await around.makeRoom(place.id)
  if (isPanelDisposed || !shown || getScrollKey() !== context) return
  around.putBack(place)
  around.follow()
}

function restoreScrollPosition(instanceId = props.instance?.id || chat._instanceId, tab = viewActiveTab.value) {
  const el = messagesEl.value
  const key = getScrollKey(instanceId, tab)
  if (!el || !key) return false
  const saved = scrollPositions.get(key)
  if (saved == null) {
    el.scrollTop = el.scrollHeight
    updateNearBottom()
    return false
  }
  const place = isHistoryMode.value ? places.get(key) : null
  if (place && around.putBack(place)) {
    updateNearBottom()
    settleAt(place)
    return true
  }
  el.scrollTop = Math.max(0, Math.min(saved, el.scrollHeight - el.clientHeight))
  updateNearBottom()
  return true
}

let scrollStateFrame = null
let scrolledUp = false
let touchY = null
// An expansion whose anchor cannot be restored leaves the viewport pinned
// at the top, where no further scroll delta arrives. The gesture itself
// must still be able to ask for the next batch.
function nudgeHistoryAtTop() {
  const el = messagesEl.value
  if (!el || !isHistoryMode.value || el.scrollTop > CHAT_AUTO_EXPAND_TOP_PX) return
  historyExpander.maybeExpandAtTop(el.scrollTop)
}
function onMessagesWheel(event) {
  if (event.deltaY < 0) {
    historyExpander.cancelInitialFill(true)
    nudgeHistoryAtTop()
  }
}
function onMessagesKeydown(event) {
  if (isUpKey(event) && !isWriting(event.target)) {
    historyExpander.cancelInitialFill(true)
    nudgeHistoryAtTop()
  }
}
function onMessagesTouchStart(event) {
  touchY = event.touches[0]?.clientY ?? null
}
function onMessagesTouchMove(event) {
  const y = event.touches[0]?.clientY
  if (touchY != null && y > touchY) {
    historyExpander.cancelInitialFill(true)
    nudgeHistoryAtTop()
  }
  touchY = y
}
function onMessagesScroll() {
  const el = messagesEl.value
  if (el && el.scrollTop < lastObservedScrollTop) {
    scrolledUp = true
    historyExpander.cancelInitialFill(true)
    if (!isHistoryMode.value) enterHistoryAt(windowStart.value)
    isNearBottom.value = false
    scrollScheduler.suppress()
  }
  if (el) lastObservedScrollTop = el.scrollTop
  if (scrollStateFrame !== null) return
  scrollStateFrame = requestAnimationFrame(() => {
    scrollStateFrame = null
    if (!shown) return
    updateNearBottom()
    if (isNearBottom.value) {
      leaveHistory()
      scrollScheduler.resume()
    } else if (el && scrolledUp) {
      historyExpander.maybeExpandAtTop(el.scrollTop)
    }
    if (around.hidesEnd()) around.scrolled()
    scrolledUp = false
    saveScrollPosition()
  })
}
function scrollToBottom() {
  leaveHistory()
  const el = messagesEl.value
  if (!el) return
  scrollScheduler.resume()
  el.scrollTop = el.scrollHeight
  updateNearBottom()
  saveScrollPosition()
}

/**
 * Bring the row `find()` returns into view, reading older pages until there is one; null without.
 * `until(record)` tells which records are far enough.
 */
async function openAt(find, until = null) {
  const context = getScrollKey()
  historyExpander.cancelInitialFill(true)
  forceScrollOnNextMessageUpdate.value = false
  let refused = 0
  let row = find()
  while (!row && hasOlderHistory.value && refused < 3) {
    const page = await chat.prefetchOlderHistory(viewActiveTab.value, until)
    if (isPanelDisposed || getScrollKey() !== context) return null
    const applied = !page?.discarded && chat.materializeOlderHistory(viewActiveTab.value)?.applied
    refused = applied ? 0 : refused + 1
    row = find()
  }
  if (!row) return null
  readingEpoch += 1
  scrollScheduler.suppress()
  isNearBottom.value = false
  around.stop()
  around.showAround(viewMessages.value.findIndex((message) => message.id === row.id))
  const show = () => messagesEl.value?.querySelector(`[data-message-id="${CSS.escape(String(row.id))}"]`)?.scrollIntoView?.({ block: "start" })
  await nextTick()
  show()
  await around.makeRoom(String(row.id))
  if (isPanelDisposed || getScrollKey() !== context) return null
  show()
  around.follow()
  return row
}
const seeking = useLanding({ chat, tabKey: viewActiveTab, openAt, viewportEl: messagesEl, hasOlder: hasOlderHistory })

const scrollScheduler = createChatScrollScheduler({
  afterDomCommit: nextTick,
  requestFrame: (callback) => requestAnimationFrame(callback),
  cancelFrame: (id) => cancelAnimationFrame(id),
  shouldScroll: () => isNearBottom.value,
  scroll: scrollToBottom,
})
const scheduleScrollToBottom = (force = false) => scrollScheduler.schedule(force, scrollScope.value)

const messageTailSignature = computed(() => {
  const messages = viewMessages.value
  const last = messages[messages.length - 1]
  if (!last) return "0"
  const contentLen = typeof last.content === "string" ? last.content.length : Array.isArray(last.content) ? last.content.length : 0
  const parts = Array.isArray(last.parts)
    ? last.parts
        .map((part) => {
          if (part.type === "text") return `t:${part.content?.length || 0}`
          return `o:${part.status || ""}:${part.result?.length || 0}:${part.children?.length || 0}`
        })
        .join("|")
    : ""
  return `${messages.length}:${last.id}:${last.role}:${contentLen}:${parts}`
})

watch(
  () => [scrollScope.value, messageTailSignature.value],
  ([scope, nextSig], previous) => {
    const [previousScope, prevSig] = previous || []
    if (scope !== previousScope || !prevSig || nextSig === prevSig) return
    const force = forceScrollOnNextMessageUpdate.value
    forceScrollOnNextMessageUpdate.value = false
    scheduleScrollToBottom(force)
  },
)

watch(
  scrollScope,
  (scope, previousScope) => {
    readingEpoch += 1
    historyExpander.cancelInitialFill()
    scrolledUp = false
    around.stop()
    scrollScheduler.invalidate()
    scrollScheduler.resume()
    historyExpander.cancelIdleExpand()
    if (scrollStateFrame !== null) {
      cancelAnimationFrame(scrollStateFrame)
      scrollStateFrame = null
    }
    if (previousScope?.instanceId && previousScope.tab) {
      saveScrollPosition(previousScope.instanceId, previousScope.tab)
    }
    restoreRows(getScrollKey(scope.instanceId, scope.tab))
    nextTick(() => {
      if (scope !== scrollScope.value) return
      const hadSavedScroll = restoreScrollPosition(scope.instanceId, scope.tab)
      forceScrollOnNextMessageUpdate.value = !hadSavedScroll
    })
  },
  { immediate: true },
)

watch(
  () => [scrollScope.value, chat._instanceGeneration, chat.historyPageByTab?.[viewActiveTab.value]?.historyId],
  () => {
    if (!chat.historyPageByTab?.[viewActiveTab.value]?.historyId) historyExpander.cancelInitialFill()
    else nextTick(() => historyExpander.startInitialFill())
  },
  { flush: "post" },
)

onMounted(() => {
  nextTick(() => historyExpander.startInitialFill())
})
let followingWhenHidden = true
onDeactivated(() => {
  followingWhenHidden = isNearBottom.value && !isHistoryMode.value
  shown = false
  around.stop()
})
onActivated(() => {
  if (shown) return
  shown = true
  nextTick(() => {
    if (!messagesEl.value || !shown) return
    if (followingWhenHidden) scrollToBottom()
    else {
      restoreRows(getScrollKey())
      nextTick(() => shown && restoreScrollPosition())
    }
  })
})
onUnmounted(() => {
  isPanelDisposed = true
  readingEpoch += 1
  scrollScheduler.dispose()
  historyExpander.dispose()
  around.stop()
  if (scrollStateFrame !== null) cancelAnimationFrame(scrollStateFrame)
})
</script>

<style scoped src="./chat-panel.css"></style>
