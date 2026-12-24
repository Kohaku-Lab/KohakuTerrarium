<template>
  <div class="h-full flex flex-col bg-warm-100 dark:bg-[#211F1D]" :class="showFocusRing ? 'ring-1 ring-inset ring-iolite/40' : ''" @focusin="onGroupFocus" @mousedown="onGroupFocus">
    <SideConversationHost :side="sideConversation" />
    <div role="tablist" class="flex items-end gap-0 px-4 pt-2 shrink-0 min-w-0">
      <div class="flex items-end overflow-x-auto scrollbar-none min-w-0">
        <div v-for="tab in viewTabs" :key="tab" role="tab" tabindex="0" :draggable="!!props.groupId" :aria-selected="viewActiveTab === tab" class="relative flex items-center gap-1.5 px-3.5 py-2 kt-text-body font-medium cursor-pointer select-none rounded-t-lg -mb-px transition-colors shrink-0" :class="[isCompact ? 'min-h-11' : '', viewActiveTab === tab ? 'bg-white dark:bg-warm-900 text-warm-800 dark:text-warm-200 border border-warm-200 dark:border-warm-700 border-b-white dark:border-b-warm-900 z-10' : `${isCompact ? 'text-warm-600 dark:text-warm-400' : 'text-warm-400 dark:text-warm-500'} hover:text-warm-600 dark:hover:text-warm-400 border border-transparent`]" @click="onTabClick(tab)" @keydown.enter="onTabClick(tab)" @keydown.space.prevent="onTabClick(tab)" @dragstart="onTabDragStart($event, tab)" @dragend="onTabDragEnd" @dragover.prevent="onTabStripDragOver($event)" @drop.prevent.stop="onTabStripDrop($event, viewTabs.indexOf(tab))">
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
            <span>{{ tab }}</span>
            <SiteChip v-if="getCreatureHomeNode(tab)" :node-id="getCreatureHomeNode(tab)" />
          </template>

          <button v-if="!readOnly && tab !== 'root' && (viewTabs.length > 1 || multipleGroupsExist)" class="ml-1 w-7 h-7 sm:w-4 sm:h-4 flex items-center justify-center rounded-sm text-warm-400 hover:text-warm-600 dark:hover:text-warm-300 transition-colors" :aria-label="t('chat.closeTab', { tab })" @click.stop="closeTab(tab)">
            <div class="i-carbon-close kt-text-body sm:kt-text-micro" />
          </button>
        </div>
      </div>

      <div v-if="isCompact && props.instance?.id && !readOnly" class="flex items-center px-2 py-1 -mb-px chat-model-switcher">
        <ModelSwitcher :instance-id="props.instance.id" />
      </div>

      <div v-if="activeTokens > 0 || (!isCompact && viewModelDisplay) || (!props.instance?.id && viewModelDisplay) || readOnly" class="flex items-center gap-2 px-2 py-2 -mb-px kt-text-micro text-warm-400 font-mono">
        <template v-if="(!isCompact || !props.instance?.id || readOnly) && viewModelDisplay">
          <span class="text-warm-500" :title="viewModelDisplay">{{ nameOfModel(viewModelDisplay) }}</span>
          <span v-if="activeTokens > 0" class="text-warm-300 dark:text-warm-600">|</span>
        </template>
        <template v-if="activeTokens > 0">
          <span class="i-carbon-meter text-amber" />
          <span :title="t('chat.cumulativeInputTokens')">{{ t("common.in") }}: {{ formatTokens(activeUsage.prompt) }}</span>
          <span v-if="activeUsage.cached > 0" class="text-aquamarine-shadow dark:text-aquamarine-light" :title="t('chat.cachedInputTokens')">({{ t("common.cached") }} {{ formatTokens(activeUsage.cached) }})</span>
          <span :title="t('chat.cumulativeOutputTokens')">{{ t("common.out") }}: {{ formatTokens(activeUsage.completion) }}</span>
        </template>
        <template v-if="viewModelInfo.compactThreshold > 0 && activeUsage.prompt > 0">
          <span class="text-warm-300 dark:text-warm-600">|</span>
          <span :class="contextPct >= 80 ? 'text-coral' : contextPct >= 60 ? 'text-amber' : ''" :title="t('chat.contextTitle', { current: formatTokens(activeUsage.lastPrompt || 0), limit: formatTokens(viewModelInfo.compactThreshold) })">{{ t("common.context") }}: {{ contextPct }}%</span>
        </template>
      </div>

      <div class="flex-1 border-b border-b-warm-200 dark:border-b-warm-700" />
    </div>

    <div ref="bubbleEl" class="flex-1 mx-4 mb-4 bg-white dark:bg-warm-900 rounded-b-xl rounded-tr-xl border border-warm-200 dark:border-warm-700 border-t-0 overflow-hidden flex flex-col shadow-sm relative" :class="{ 'ring-2 ring-iolite/40 ring-inset': dragOver }" @dragenter="onBubbleDragEnter" @dragleave="onBubbleDragLeave" @dragover="onBubbleDragOver" @drop="onBubbleDrop">
      <template v-if="props.groupId && tabDragHoverEdge">
        <div v-if="tabDragHoverEdge === 'left'" class="absolute inset-y-0 left-0 w-1/4 bg-iolite/15 dark:bg-iolite-light/12 border-r-2 border-iolite/50 pointer-events-none z-20" />
        <div v-if="tabDragHoverEdge === 'right'" class="absolute inset-y-0 right-0 w-1/4 bg-iolite/15 dark:bg-iolite-light/12 border-l-2 border-iolite/50 pointer-events-none z-20" />
        <div v-if="tabDragHoverEdge === 'top'" class="absolute inset-x-0 top-0 h-1/4 bg-iolite/15 dark:bg-iolite-light/12 border-b-2 border-iolite/50 pointer-events-none z-20" />
        <div v-if="tabDragHoverEdge === 'bottom'" class="absolute inset-x-0 bottom-0 h-1/4 bg-iolite/15 dark:bg-iolite-light/12 border-t-2 border-iolite/50 pointer-events-none z-20" />
        <div v-if="tabDragHoverEdge === 'center'" class="absolute inset-0 bg-iolite/8 dark:bg-iolite-light/8 border-2 border-iolite/40 rounded pointer-events-none z-20" />
      </template>
      <div class="h-0.5 w-full bg-gradient-to-r from-iolite/30 via-taaffeite/20 to-aquamarine/30" />

      <div v-if="dragOver && !readOnly" class="absolute inset-0 z-10 flex items-center justify-center bg-iolite/5 dark:bg-iolite/10 backdrop-blur-sm pointer-events-none">
        <div class="px-4 py-2 rounded-lg bg-white dark:bg-warm-900 border border-solid border-iolite/40 shadow-lg kt-text-body text-iolite dark:text-iolite-light font-medium"><span class="i-carbon-upload mr-1" /> {{ t("chat.dropToAttach") }}</div>
      </div>

      <ChatTranscriptSection class="kt-conversation-host" :messages="windowMessages" :message-offset="windowStart" :total-count="viewMessages.length" :previous-message="windowStart > 0 ? viewMessages[windowStart - 1] : null" :empty-title="resolvedEmptyTitle" :empty-subtitle="resolvedEmptySubtitle" :processing="showKohakUwUingIndicator" :processing-label="kohakuwuingLabel" :reconnecting="chat.wsStatus === 'reconnecting'" :reconnect-label="t('chat.disconnected')" :partial="!!chat.tokenUsage[viewActiveTab]?.partial" :partial-label="historyPartialLabel" :has-newer="!!chat.historyPageByTab[viewActiveTab]?.hasNewer" :newer-label="historyNewerLabel" :reset-required="!!chat.historyPageByTab[viewActiveTab]?.resetRequired" :reset-label="t('common.refresh')" :can-load-earlier="windowStart > 0 || hasOlderHistory" :earlier-count="windowStart" :earlier-label="windowStart ? t('chat.showEarlier', { count: windowStart }) : t('sessionViewer.trace.turn.loadMore')" :render-message="renderTranscriptMessage" @load-earlier="loadEarlierMessages" @reload="reloadHistoryPage" @scroll="onMessagesScroll" @viewport-ready="onTranscriptViewportReady" @wheel="onMessagesWheel" @keydown="onMessagesKeydown" @touchstart="onMessagesTouchStart" @touchmove="onMessagesTouchMove" />

      <div v-if="!readOnly && activeQueue.length" class="px-4 pt-2 flex flex-col gap-1.5">
        <template v-for="qm in visibleQueued" :key="qm.id">
          <WaitingEventRow v-if="qm.waitingEvent" :row="qm" />
          <div v-else class="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-amber/5 dark:bg-amber/5 border border-amber/20 kt-text-body" :class="{ 'opacity-50': qm.cancelling }">
            <span class="i-carbon-time text-amber/60 kt-text-body flex-shrink-0" />
            <template v-if="editingQueueId === qm.eventId">
              <input v-model="editQueueText" class="flex-1 min-w-0 bg-transparent border border-amber/30 rounded px-2 py-0.5 kt-text-body focus:outline-none focus:border-amber" @keydown.enter.prevent="saveEditQueue(qm)" @keydown.esc="cancelEditQueue" />
              <button class="kt-text-body text-iolite hover:underline flex-shrink-0" @click="saveEditQueue(qm)">{{ t("common.save") }}</button>
              <button class="kt-text-body text-warm-400 hover:underline flex-shrink-0" @click="cancelEditQueue">{{ t("common.cancel") }}</button>
            </template>
            <template v-else>
              <span class="text-warm-500 truncate flex-1">{{ qm.content }}</span>
              <template v-if="qm.unsent">
                <span class="text-coral-shadow dark:text-coral-light kt-text-caption flex-shrink-0" :title="t('chat.unsentHint')">{{ t("chat.unsent") }}</span>
                <button class="i-carbon-send text-warm-400 hover:text-iolite kt-text-body flex-shrink-0" :title="t('chat.unsentSend')" :aria-label="t('chat.unsentSend')" :disabled="qm.cancelling" @click="chat.sendUnsentMessage(viewActiveTab, qm.eventId)" />
              </template>
              <span v-else class="text-warm-500 kt-text-caption flex-shrink-0">{{ t("chat.queued") }}</span>
              <button v-if="!qm.locked" class="i-carbon-edit text-warm-400 hover:text-iolite kt-text-body flex-shrink-0" :title="t('chat.queueEdit')" :disabled="qm.cancelling" @click="startEditQueue(qm)" />
              <button class="i-carbon-close text-warm-400 hover:text-coral kt-text-body flex-shrink-0" :title="t('chat.queueCancel')" :disabled="qm.cancelling" @click="chat.cancelQueuedMessage(viewActiveTab, qm.eventId)" />
            </template>
          </div>
        </template>
        <button v-if="hiddenQueuedCount > 0" class="self-start kt-text-body text-amber-shadow dark:text-amber-light hover:underline" @click="queueExpanded = !queueExpanded">
          {{ queueExpanded ? t("chat.queueCollapse") : t("chat.queueShowMore", { count: hiddenQueuedCount }) }}
        </button>
      </div>

      <div v-if="!readOnly" class="px-4 pb-4 pt-2 border-t border-t-warm-100 dark:border-t-warm-800">
        <div v-if="showPendingBanner" class="mb-2 flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-amber/10 dark:bg-amber/15 border border-amber/30 kt-text-caption">
          <span class="i-carbon-warning-alt text-amber" />
          <span class="text-amber-shadow dark:text-amber-light">{{ t("chat.pendingBanner", { count: pendingCount }) }}</span>
          <button class="ml-auto text-amber hover:underline" @click="scrollToPending">{{ t("chat.pendingShow") }}</button>
        </div>
        <p v-if="movePending" class="kt-text-caption text-amber-shadow dark:text-amber-light" role="status">{{ t(PROJECT_MOVE_HINT) }}</p>
        <ChatComposer ref="composerEl" v-model="inputText" v-model:attachments="attachments" :disabled="movePending" :allow-interrupt-when-disabled="movePending" :processing="viewProcessing && !btwDraft" :compact-mode="isCompact" :managed-submit="true" :placeholder="inputPlaceholder" :labels="composerLabels" aria-autocomplete="list" :aria-expanded="slashMenuOpen" aria-controls="slash-command-menu" :aria-activedescendant="slashActiveDescendant" input-role="combobox" :attachment-transform="transformAttachment" @update:attachments="onComposerAttachmentsChanged" @submit="send" @interrupt="chat.interrupt(viewActiveTab)" @compact="triggerCompact" @clear="triggerClear" @error="onAttachmentError" @input="onInputChanged" @keydown="onInputKeydown" @focus="onInputFocus" @blur="onInputBlur" @drag-state="dragOver = $event">
          <template #suggestions><SlashCommandMenu :open="slashMenuOpen" :loading="slashInventoryLoading" :error="slashInventoryError" :entries="slashMatches" :selected-index="slashSelectedIndex" @choose="chooseSlashEntry" @select-index="slashSelectedIndex = $event" /></template>
          <template #attachment-icon="{ attachment }"><span :class="attachment.kind === 'image' ? 'i-carbon-image text-iolite dark:text-iolite-light' : 'i-carbon-document text-aquamarine'" /></template>
          <template #remove-icon><span class="i-carbon-close" /></template>
          <template #file-icon><span class="i-carbon-add" /></template>
          <template #image-icon><span class="i-carbon-image" /></template>
          <template #more-icon><span class="i-carbon-add" /></template>
          <template #compact-icon><span class="i-carbon-collapse-all" /></template>
          <template #clear-icon><span class="i-carbon-clean" /></template>
          <template #stop-icon><span class="i-carbon-stop-filled" /></template>
          <template #send-icon><span class="i-carbon-send" /></template>
        </ChatComposer>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ElMessage, ElMessageBox } from "element-plus"

import { h, inject, provide } from "vue"

import SideConversationHost from "@/features/chat/subagent/SideConversationHost.vue"
import { useSideConversation } from "@/features/chat/subagent/useSideConversation"
import StatusDot from "@/design/StatusDot.vue"
import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { ChatComposer, ChatTranscriptSection, WaitingEventRow } from "@kohakuterrarium/chat-ui"
import { chatViewState, isTailRenderBudgetFull, useChatRenderWindow, CHAT_RENDER_EXPAND_MESSAGE_LIMIT, CHAT_RENDER_EXPAND_UNIT_BUDGET, CHAT_RENDER_MESSAGE_LIMIT, CHAT_RENDER_UNIT_BUDGET } from "@/features/chat/transcript/chatRenderWindow"
import { createChatHistoryExpander, captureSemanticAnchor, CHAT_AUTO_EXPAND_TOP_PX, EMPTY_BATCH } from "@/features/chat/transcript/chatHistoryExpand"
import { createChatScrollScheduler } from "@/features/chat/transcript/chatScrollScheduler"
import SlashCommandMenu from "@/features/chat/composer/slash/SlashCommandMenu.vue"
import { toolArgsProgressLabel } from "@/features/chat/tools/toolArgsProgress"
import { isOpenQuestion } from "@/features/chat/widgets/widgetModel"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import ModelSwitcher from "@/features/models/switcher/ModelSwitcher.vue"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useSlashCommandCompletion } from "@/features/chat/composer/slash/useSlashCommandCompletion"
import { useAwayMedia } from "@/features/session/model/files/awayMedia"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { createBrowserMediaResolver, provideMediaResolver } from "@/features/chat/markdown/mediaResolver"
import { _parseSlashCommand, useChatStore } from "@/features/chat/store/chat"
import { runsAsCommand } from "@/features/chat/store/commandResults"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { isProjectMovePendingError, PROJECT_MOVE_HINT } from "@/features/shell/store/projectMove"
import { useChatTabDrag } from "@/features/chat/panel/useChatTabDrag"
import { appendDroppedPaths, useDesktopFileDrop } from "@/platform/desktop/useDesktopFileDrop"
import { useI18n } from "@/platform/i18n/i18n"
import { terrariumAPI, agentAPI } from "@/platform/api/api"
import { buildMessageParts, formatBytes } from "@/features/chat/composer/chatAttachments"
import { attachmentSaver } from "@/features/chat/composer/attachmentSaver"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"
import { shouldSendOnEnter } from "@/features/chat/composer/chatInput"
import { waitingCount, waitingRows } from "@/features/chat/store/inbound/waitingEvents"
import { handleSlashKeydown } from "@kohakuterrarium/chat-ui"
const QUEUE_VISIBLE = 5

const props = defineProps({
  instance: { type: Object, required: true },
  readOnly: { type: Boolean, default: false },
  emptyTitle: { type: String, default: "" },
  emptySubtitle: { type: String, default: "" },
  groupId: { type: String, default: null },
})

const emit = defineEmits(["focus-group"])

const injectedChat = inject("chatStore", null)
const chat = injectedChat || useChatStore(props.instance?.id || props.instance?.graph_id || undefined)
provide("chatStore", chat)
provideMediaResolver(createBrowserMediaResolver(() => ({ session: chat._instanceGraphId || chat._instanceId, creature: creatureNameFor(chat.activeTab, chat._rootSourceName) }), useAwayMedia()))
const { t } = useI18n()
const { isCompact, byFinger } = useDensity()
const inputText = ref("")
const composerRevision = ref(0)
const submitInFlight = ref(false)
const messagesEl = ref(null)
const composerEl = ref(null)
const bubbleEl = ref(null)
useDesktopFileDrop(bubbleEl, {
  enabled: () => !props.readOnly && !movePending.value,
  onHover: (value) => (dragOver.value = value),
  onPaths: (paths) => {
    inputText.value = appendDroppedPaths(inputText.value, paths)
    nextTick(() => composerEl.value?.focus?.())
  },
})
const attachments = ref([])
registerUnsaved("attachments", () => attachments.value.length > 0)
const queueExpanded = ref(false)
const dragOver = ref(false)
let fileDragDepth = 0

const viewGroup = computed(() => (props.groupId ? chat.groups?.[props.groupId] || null : null))
const viewTabs = computed(() => (viewGroup.value ? viewGroup.value.tabs : chat.tabs))
const viewActiveTab = computed(() => (viewGroup.value ? viewGroup.value.activeTab : chat.activeTab))
const sideConversation = useSideConversation({ chat, tabKey: viewActiveTab })
const viewInstanceId = computed(() => props.instance?.id || chat._instanceId || null)
const movePending = computed(() => chat.isWorkspaceMovePending?.(viewInstanceId.value) ?? false)
const scrollScope = computed(() => ({
  groupId: props.groupId,
  instanceId: viewInstanceId.value,
  tab: viewActiveTab.value,
}))
const viewMessages = computed(() => {
  const t = viewActiveTab.value
  return t ? chat.messagesByTab[t] || [] : []
})
watch(
  () => [viewActiveTab.value, props.readOnly, chat._instanceGeneration, chat.wsStatus, chat._historyLoaded],
  () => {
    if (!props.readOnly) void chat.ensureVisibleHistory(viewActiveTab.value)
  },
  { immediate: true },
)
const btwDraft = computed(() => !viewActiveTab.value?.startsWith("ch:") && _parseSlashCommand(inputText.value)?.command === "btw")
const viewProcessing = computed(() => {
  const t = viewActiveTab.value
  return t ? !!chat.processingByTab[t] : false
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
const isFocusedGroup = computed(() => !!(props.groupId && chat.focusedGroupId === props.groupId))

const multipleGroupsExist = computed(() => Object.keys(chat.groups || {}).length > 1)

const showFocusRing = computed(() => isFocusedGroup.value && multipleGroupsExist.value)

function onTabClick(tab) {
  if (props.groupId) {
    chat.setGroupActiveTab(props.groupId, tab)
    chat.setFocusedGroup(props.groupId)
    emit("focus-group", props.groupId)
  } else {
    chat.setActiveTab(tab)
  }
}

function onGroupFocus() {
  if (!props.groupId) return
  if (chat.focusedGroupId !== props.groupId) {
    chat.setFocusedGroup(props.groupId)
  }
  emit("focus-group", props.groupId)
}

const { activeDescendant: slashActiveDescendant, choose: chooseSlashEntry, dismiss: dismissSlashMenu, entries: slashMatches, error: slashInventoryError, loading: slashInventoryLoading, move: moveSlashSelection, open: slashMenuOpen, reopen: reopenSlashMenu, selectedIndex: slashSelectedIndex } = useSlashCommandCompletion({ chat, inputText, activeTabKey: viewActiveTab })

const tabDrag = useChatTabDrag(chat)
const tabDragHoverEdge = computed(() => (props.groupId ? tabDrag.isHoveringEdgeOf(props.groupId) : null))

function onTabDragStart(ev, tab) {
  if (!props.groupId) return
  tabDrag.onTabDragStart(ev, props.groupId, tab)
}
function onTabDragEnd() {
  tabDrag.onTabDragEnd()
}
function onTabStripDragOver(ev) {
  if (!props.groupId) return
  tabDrag.onTabStripDragOver(ev, props.groupId)
}
function onTabStripDrop(ev, dstIndex) {
  if (!props.groupId) return
  tabDrag.onTabStripDrop(ev, props.groupId, dstIndex)
}
function hasDraggedFiles(ev) {
  return Array.from(ev.dataTransfer?.types || []).includes("Files")
}
function onBubbleDragEnter(ev) {
  if (props.readOnly || !hasDraggedFiles(ev)) return
  ev.preventDefault()
  fileDragDepth += 1
  dragOver.value = true
}
function onBubbleDragLeave(ev) {
  if (hasDraggedFiles(ev)) {
    fileDragDepth = Math.max(0, fileDragDepth - 1)
    if (!fileDragDepth) dragOver.value = false
  }
  if (props.groupId) tabDrag.onBubbleDragLeave(ev, props.groupId)
}
function onBubbleDragOver(ev) {
  const types = Array.from(ev.dataTransfer?.types || [])
  const isTabDrag = props.groupId && types.includes("application/x-kt-tab")
  if (isTabDrag) {
    tabDrag.onBubbleDragOver(ev, props.groupId)
    return
  }
  if (hasDraggedFiles(ev) || types.includes("text/uri-list") || types.includes("text/plain")) {
    ev.preventDefault()
  }
}

const activeQueue = computed(() => {
  const t = viewActiveTab.value
  return t ? waitingRows(chat.queuedMessagesByTab[t], chat.waitingByTab[t]) : []
})
const visibleQueued = computed(() => {
  const queue = activeQueue.value
  if (queueExpanded.value || queue.length <= QUEUE_VISIBLE) return queue
  return queue.slice(0, QUEUE_VISIBLE)
})
const hiddenQueuedCount = computed(() => waitingCount(activeQueue.value.slice(QUEUE_VISIBLE)))

const editingQueueId = ref(null)
const editQueueText = ref("")
function startEditQueue(qm) {
  editingQueueId.value = qm.eventId
  editQueueText.value = qm.content || ""
}
function cancelEditQueue() {
  editingQueueId.value = null
  editQueueText.value = ""
}
function saveEditQueue(qm) {
  if (editQueueText.value.trim()) {
    chat.editQueuedMessage(viewActiveTab.value, qm.eventId, editQueueText.value)
  }
  cancelEditQueue()
}

function draftKey() {
  const instanceId = props.instance?.id || chat._instanceId || ""
  const tab = viewActiveTab.value || ""
  if (!instanceId || !tab || props.readOnly) return ""
  const suffix = props.groupId ? `.${props.groupId}` : ""
  return `kt.chat.draft.${instanceId}.${tab}${suffix}`
}

function restoreDraft() {
  const key = draftKey()
  if (!key) {
    inputText.value = ""
    return
  }
  inputText.value = readLocalPref(key) || ""
  nextTick(() => composerEl.value?.resize())
}

function persistDraft() {
  const key = draftKey()
  if (!key) return
  writeLocalPref(key, inputText.value || null)
}

const activeUsage = computed(() => {
  const tab = viewActiveTab.value
  if (!tab) return { prompt: 0, completion: 0, total: 0 }
  return chat.tokenUsage[tab] || { prompt: 0, completion: 0, total: 0 }
})

const activeTokens = computed(() => activeUsage.value.total)
const composerLabels = computed(() => ({
  attachFile: t("chat.attachFile"),
  attachImage: t("chat.attachImage"),
  clear: t("chat.clearContext"),
  compact: t("chat.compactContext"),
  message: inputPlaceholder.value,
  moreActions: t("chat.moreActions"),
  removeAttachment: "Remove {name}",
  send: t("chat.sendMessage"),
  stop: t("chat.stopGeneration"),
}))

const contextPct = computed(() => {
  const threshold = viewModelInfo.value.compactThreshold
  const lastPrompt = activeUsage.value.lastPrompt || 0
  if (!threshold || !lastPrompt) return 0
  return Math.round((lastPrompt / threshold) * 100)
})

function formatTokens(n) {
  if (n >= 1000000) return (n / 1000000).toFixed(1) + "M"
  if (n >= 1000) return (n / 1000).toFixed(1) + "K"
  return String(n)
}

const inputPlaceholder = computed(() => {
  const tab = viewActiveTab.value
  if (!tab) return t("chat.selectTab")
  if (tab.startsWith("ch:")) return t("chat.sendToChannel", { channel: tab.slice(3) })
  return t("chat.messagePlaceholder")
})

const resolvedEmptyTitle = computed(() => props.emptyTitle || t("chat.noMessagesYet"))
const resolvedEmptySubtitle = computed(() => props.emptySubtitle || t("chat.getStarted"))

const pendingCount = computed(() => {
  const tab = viewActiveTab.value
  if (!tab) return 0
  const list = chat.messagesByTab?.[tab] || []
  return list.filter(isOpenQuestion).length
})

const showPendingBanner = computed(() => pendingCount.value > 0 && inputText.value.length > 0)

const viewRunningJobCount = computed(() => chat.runningJobCountForTab(viewActiveTab.value))
const viewModelRecovery = computed(() => chat.modelRecoveryForTab?.(viewActiveTab.value))
const viewToolArgsProgress = computed(() => chat.toolArgsProgressForTab?.(viewActiveTab.value) || null)

const showKohakUwUingIndicator = computed(() => {
  if (viewModelRecovery.value) return true
  if (viewRunningJobCount.value > 0) return true
  if (!props.groupId || isFocusedGroup.value) {
    return chat.processing && chat.viewingRunningBranch
  }
  return viewProcessing.value
})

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

const kohakuwuingLabel = computed(() => {
  const streaming = !props.groupId || isFocusedGroup.value ? chat.processing && chat.viewingRunningBranch : viewProcessing.value
  const bgCount = viewRunningJobCount.value
  if (viewModelRecovery.value) {
    const key = viewModelRecovery.value === "waiting" ? "chat.processingRetry" : "chat.processingRecovery"
    return t(bgCount ? `${key}Bg` : key, { n: bgCount })
  }
  const writing = toolArgsProgressLabel(viewToolArgsProgress.value, t)
  if (writing) return writing
  if (streaming && bgCount) return t("chat.processingStreamingBg", { n: bgCount })
  if (streaming) return t("chat.processingStreaming")
  if (bgCount) return t("chat.processingWaitingBg", { n: bgCount })
  return t("chat.processing")
})

async function scrollToPending() {
  const tab = viewActiveTab.value
  if (!tab) return
  const list = chat.messagesByTab?.[tab] || []
  const target = list.filter(isOpenQuestion).pop()
  if (!target) return
  const targetIdx = list.indexOf(target)
  scrollScheduler.suppress()
  isNearBottom.value = false
  if (targetIdx >= 0 && targetIdx < windowStart.value) {
    enterHistoryAt(targetIdx)
    await nextTick()
  }
  const el = messagesEl.value
  if (!el) return
  const node = el.querySelector(`[data-message-id="${target.id}"]`)
  if (node && typeof node.scrollIntoView === "function") {
    node.scrollIntoView({ behavior: "smooth", block: "center" })
  } else {
    el.scrollTop = el.scrollHeight
  }
}

function getCreatureStatus(name) {
  const creature = props.instance.creatures.find((c) => c.name === name)
  return creature?.status || "idle"
}

function getCreatureHomeNode(name) {
  const creature = props.instance.creatures.find((c) => c.name === name)
  return creature?.home_node || props.instance?.home_node || (props.readOnly ? "" : "_host")
}

function closeTab(tab) {
  if (props.readOnly) return
  chat.closeTab(tab)
}

function onInputKeydown(e) {
  if (movePending.value) return
  if (props.readOnly) return
  if (
    handleSlashKeydown(e, {
      open: slashMenuOpen.value,
      entries: slashMatches.value,
      selectedIndex: slashSelectedIndex.value,
      move: moveSlashSelection,
      choose: chooseSlashEntry,
      dismiss: dismissSlashMenu,
    })
  )
    return
  if (shouldSendOnEnter(e, { isTouch: byFinger.value })) {
    e.preventDefault()
    send()
  }
}

function onInputChanged() {
  composerRevision.value += 1
  chat.markSlashTarget(viewActiveTab.value, null)
}

function onInputFocus() {
  reopenSlashMenu()
}

function onInputBlur() {}

const isNearBottom = ref(true)
const forceScrollOnNextMessageUpdate = ref(true)
const { scrollPositions, windowStarts } = chatViewState(chat)

function getScrollKey(instanceId = props.instance?.id || chat._instanceId, tab = viewActiveTab.value, groupId = props.groupId) {
  if (!instanceId || !tab) return ""
  const suffix = groupId ? `:${groupId}` : ""
  return `${instanceId}:${tab}${suffix}`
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
const { enterHistoryAt, expandHistory, isHistoryMode, leaveHistory: _leaveHistory, restoreHistory, windowMessages, windowStart } = useChatRenderWindow(viewMessages, () => getScrollKey(), windowStarts)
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

// A live turn mutates the projected range, so an older page cannot merge
// until it finishes; say so instead of spending a request it would discard.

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
function updateNearBottom() {
  const el = messagesEl.value
  if (!el) return
  isNearBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 80
  lastObservedScrollTop = el.scrollTop
}

function saveScrollPosition(instanceId = props.instance?.id || chat._instanceId, tab = viewActiveTab.value, groupId = props.groupId) {
  const el = messagesEl.value
  const key = getScrollKey(instanceId, tab, groupId)
  if (!el || !key) return
  // A reader following the tail comes back to the tail, not to an offset the conversation has outgrown.
  if (isNearBottom.value && !isHistoryMode.value) scrollPositions.delete(key)
  else scrollPositions.set(key, el.scrollTop)
}

function restoreScrollPosition(instanceId = props.instance?.id || chat._instanceId, tab = viewActiveTab.value, groupId = props.groupId) {
  const el = messagesEl.value
  const key = getScrollKey(instanceId, tab, groupId)
  if (!el || !key) return false
  const saved = scrollPositions.get(key)
  if (saved == null) {
    el.scrollTop = el.scrollHeight
    updateNearBottom()
    return false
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
  if (["ArrowUp", "PageUp", "Home"].includes(event.key)) {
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
    updateNearBottom()
    if (isNearBottom.value) {
      leaveHistory()
      scrollScheduler.resume()
    } else if (el && scrolledUp) {
      historyExpander.maybeExpandAtTop(el.scrollTop)
    }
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
  () => [scrollScope.value, viewProcessing.value],
  ([scope, val], previous) => {
    if (scope === previous?.[0] && val) scheduleScrollToBottom()
  },
)

watch(
  scrollScope,
  (scope, previousScope) => {
    readingEpoch += 1
    historyExpander.cancelInitialFill()
    scrolledUp = false
    scrollScheduler.invalidate()
    scrollScheduler.resume()
    historyExpander.cancelIdleExpand()
    if (scrollStateFrame !== null) {
      cancelAnimationFrame(scrollStateFrame)
      scrollStateFrame = null
    }
    if (previousScope?.instanceId && previousScope.tab) {
      saveScrollPosition(previousScope.instanceId, previousScope.tab, previousScope.groupId)
    }
    restoreHistory(getScrollKey(scope.instanceId, scope.tab, scope.groupId))
    restoreDraft()
    nextTick(() => {
      if (scope !== scrollScope.value) return
      const hadSavedScroll = restoreScrollPosition(scope.instanceId, scope.tab, scope.groupId)
      forceScrollOnNextMessageUpdate.value = !hadSavedScroll
    })
  },
  { immediate: true },
)

// The refused older-page fetch resumes on its own once the turn ends, so a
// reader parked at the top does not have to gesture again.
watch(viewProcessing, (processing) => {
  if (processing || !isHistoryMode.value) return
  const el = messagesEl.value
  if (el && el.scrollTop <= CHAT_AUTO_EXPAND_TOP_PX) historyExpander.maybeExpandAtTop(el.scrollTop)
})

watch(
  () => [scrollScope.value, chat._instanceGeneration, chat.historyPageByTab?.[viewActiveTab.value]?.historyId],
  () => {
    if (!chat.historyPageByTab?.[viewActiveTab.value]?.historyId) historyExpander.cancelInitialFill()
    else nextTick(() => historyExpander.startInitialFill())
  },
  { flush: "post" },
)

watch(inputText, () => {
  persistDraft()
})

function onComposerAttachmentsChanged() {
  composerRevision.value += 1
}

function onBubbleDrop(e) {
  fileDragDepth = 0
  dragOver.value = false
  e.preventDefault()
  if (!props.readOnly && hasDraggedFiles(e)) {
    e.stopPropagation()
    composerEl.value?.addFiles(e.dataTransfer?.files || [], undefined, "drop")
    return
  }
  if (!props.groupId || !Array.from(e.dataTransfer?.types || []).includes("application/x-kt-tab")) return
  e.stopPropagation()
  tabDrag.onBubbleDrop(e, props.groupId)
}

function onAttachmentError(error) {
  if (error.code === "too-large") {
    ElMessage.error(t("chat.attachmentTooLarge", { name: error.name, size: formatBytes(error.size), limit: formatBytes(error.limit) }))
  } else if (error.code === "not-image") {
    ElMessage.error(t("chat.attachmentNotImage", { name: error.name }))
  } else {
    ElMessage.error(error.error?.message || String(error.error || error.code))
  }
}

function transformAttachment(file, kind, source) {
  if (source !== "paste" || (file.name && file.name !== "image.png" && file.name !== "blob")) return file
  return renameClipboardBlob(file, kind || ((file.type || "").startsWith("image/") ? "image" : "file"))
}

function renameClipboardBlob(file, kind) {
  const ts = new Date().toISOString().replace(/[:.]/g, "-").replace(/T/, "_").replace(/Z$/, "")
  const ext = (file.type.split("/")[1] || (kind === "image" ? "png" : "bin")).split("+")[0] // image/svg+xml 閳?svg
  const stem = kind === "image" ? `pasted-image-${ts}` : `pasted-file-${ts}`
  try {
    return new File([file], `${stem}.${ext}`, {
      type: file.type,
      lastModified: file.lastModified,
    })
  } catch {
    return file
  }
}

async function send() {
  if (submitInFlight.value || props.readOnly || movePending.value || (!inputText.value.trim() && attachments.value.length === 0)) return
  submitInFlight.value = true
  let holding = true
  const release = () => {
    if (holding) submitInFlight.value = false
    holding = false
  }
  try {
    const sendTab = viewActiveTab.value
    if (!sendTab) {
      ElMessage.error("Select a chat before sending")
      return
    }
    const sendText = inputText.value
    const sendAttachments = [...attachments.value]
    const isBtw = !sendTab.startsWith("ch:") && _parseSlashCommand(sendText)?.command === "btw"
    if (isBtw && sendAttachments.length) {
      ElMessage.error("/btw accepts text only. Remove attachments first.")
      return
    }
    const sendComposerRevision = composerRevision.value
    const sendInstanceGeneration = chat._instanceGeneration
    const sendInstanceId = chat._instanceId
    const sendGraphId = chat._instanceGraphId
    const sendPropInstanceId = props.instance?.id
    const sendPropGraphId = props.instance?.graph_id
    let ownedSlashTarget = chat._slashTargetByTab?.[sendTab]
    const contextChanged = () => chat._instanceGeneration !== sendInstanceGeneration || chat._instanceId !== sendInstanceId || chat._instanceGraphId !== sendGraphId || props.instance?.id !== sendPropInstanceId || props.instance?.graph_id !== sendPropGraphId || chat.activeTab !== sendTab || viewActiveTab.value !== sendTab || inputText.value !== sendText || attachments.value.length !== sendAttachments.length || attachments.value.some((attachment, index) => attachment !== sendAttachments[index])
    const clearOwnedSlashTarget = () => {
      if (chat._slashTargetByTab?.[sendTab] === ownedSlashTarget) {
        chat.markSlashTarget(sendTab, null)
      }
    }
    if (slashMenuOpen.value && slashMatches.value.length) {
      chooseSlashEntry(slashMatches.value[slashSelectedIndex.value] || slashMatches.value[0])
      return
    }
    if (props.groupId) onGroupFocus()
    let slashTarget = null
    try {
      slashTarget = await chat.prepareSlashSend(
        {
          key: sendTab,
          creature: sendTab,
          type: sendTab?.startsWith("ch:") ? "channel" : "creature",
        },
        sendText,
      )
    } catch (err) {
      console.warn("Slash inventory lookup failed; using command fallback:", err)
    }
    if (contextChanged()) {
      clearOwnedSlashTarget()
      return
    }
    chat.markSlashTarget(sendTab, slashTarget)
    ownedSlashTarget = chat._slashTargetByTab?.[sendTab]
    let parts
    try {
      parts = await buildMessageParts(sendText, sendAttachments, { saveFile: attachmentSaver(chat, sendTab) })
    } catch (err) {
      clearOwnedSlashTarget()
      ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
      return
    }
    if (contextChanged()) {
      clearOwnedSlashTarget()
      return
    }
    const parsedCommand = _parseSlashCommand(parts)
    const inlineCommand = !isBtw && runsAsCommand(parsedCommand, slashTarget)
    if (!parsedCommand && slashTarget) clearOwnedSlashTarget()
    const resultContext = inlineCommand ? chat.registerCommandResultContext(sendTab) : null
    if (contextChanged()) {
      if (inlineCommand) chat.releaseCommandResultContext(sendTab, resultContext)
      clearOwnedSlashTarget()
      return
    }
    const commandTarget = {
      sessionId: sendGraphId || sendInstanceId,
      creatureId: sendTab || "root",
      tabKey: sendTab,
      commandText: sendText,
      inline: inlineCommand,
      resultContext,
    }
    const commandContextChanged = () => chat._instanceGeneration !== sendInstanceGeneration || chat._instanceId !== sendInstanceId || chat._instanceGraphId !== sendGraphId || props.instance?.id !== sendPropInstanceId || props.instance?.graph_id !== sendPropGraphId
    const canUseHttp = sendTab.startsWith("ch:") || inlineCommand || isBtw
    const stillOwnsComposer = () => composerRevision.value === sendComposerRevision && chat._instanceGeneration === sendInstanceGeneration && chat._instanceId === sendInstanceId && chat._instanceGraphId === sendGraphId && props.instance?.id === sendPropInstanceId && props.instance?.graph_id === sendPropGraphId && chat.activeTab === sendTab && viewActiveTab.value === sendTab && inputText.value === sendText && attachments.value.length === sendAttachments.length && attachments.value.every((attachment, index) => attachment === sendAttachments[index])
    if (!canUseHttp && chat._ws?.readyState !== WebSocket.OPEN) {
      if (inlineCommand) chat.releaseCommandResultContext(sendTab, resultContext)
      clearOwnedSlashTarget()
      ElMessage.error("Chat is not connected")
      return
    }
    let clearedDraft = false
    try {
      if (movePending.value) {
        if (inlineCommand) chat.releaseCommandResultContext(sendTab, resultContext)
        clearOwnedSlashTarget()
        return
      }
      const outcomePromise = chat.send(parts)
      let outcome
      if (!canUseHttp) outcome = await outcomePromise
      if (stillOwnsComposer()) {
        clearedDraft = true
        inputText.value = ""
        attachments.value = []
        persistDraft()
        nextTick(() => composerEl.value?.resetHeight())
      }
      if (!isBtw) {
        isNearBottom.value = true
        leaveHistory()
        scrollScheduler.resume()
        scheduleScrollToBottom(true)
      }
      if (canUseHttp) {
        // The next message need not wait for a command that runs a turn.
        release()
        outcome = await outcomePromise
      }
      if (outcome?.handled === "command") {
        if (commandContextChanged()) {
          chat.releaseCommandResultContext(commandTarget.tabKey, commandTarget.resultContext)
        } else {
          await surfaceCommandResult(outcome.result, commandTarget)
        }
      } else if (commandTarget.inline) {
        chat.releaseCommandResultContext(commandTarget.tabKey, commandTarget.resultContext)
      }
    } catch (err) {
      if (isProjectMovePendingError(err)) {
        if (inlineCommand) chat.releaseCommandResultContext(sendTab, resultContext)
        if (!commandContextChanged()) {
          if (clearedDraft && composerRevision.value === sendComposerRevision && chat.activeTab === sendTab && viewActiveTab.value === sendTab && !inputText.value && !attachments.value.length) {
            inputText.value = sendText
            attachments.value = sendAttachments
            persistDraft()
            nextTick(() => composerEl.value?.resize?.())
          }
          ElMessage.warning(t(PROJECT_MOVE_HINT))
          void useConversationsStore().fetchAll({ force: true })
        }
        return
      }
      console.error("Command failed:", err)
      if (commandContextChanged()) {
        chat.releaseCommandResultContext(commandTarget.tabKey, commandTarget.resultContext)
        return
      }
      if (commandTarget.inline) {
        chat.addCommandResult(
          commandTarget.tabKey,
          commandTarget.commandText,
          {
            error: err?.response?.data?.detail || err?.message || String(err),
          },
          commandTarget.resultContext,
        )
        if (viewActiveTab.value === commandTarget.tabKey) scheduleScrollToBottom(true)
      } else {
        ElMessage.error(`Command failed: ${err?.message || err}`)
      }
    }
  } finally {
    release()
  }
}

async function triggerCompact() {
  if (props.readOnly) return
  if (props.groupId) onGroupFocus()
  try {
    const sid = chat._instanceGraphId || chat._instanceId
    const tab = viewActiveTab.value || "root"
    const response = await terrariumAPI.executeCreatureCommand(sid, tab, "compact")
    await surfaceCommandResult(response)
  } catch (err) {
    console.error("Compact failed:", err)
    ElMessage.error(`Compact failed: ${err?.message || err}`)
  }
}

async function surfaceCommandResult(response, target = null) {
  if (!response) return
  const asks = response.data?.type === "confirm" && !response.error
  if (target?.inline && !asks) {
    chat.addCommandResult(target.tabKey, target.commandText, response, target.resultContext)
    if (viewActiveTab.value === target.tabKey) scheduleScrollToBottom(true)
    return
  }
  if (response.error) {
    ElMessage.error(response.error)
    return
  }
  const payload = response.data
  if (payload?.type === "side_conversation") {
    sideConversation.open(payload, target)
    return
  }
  if (payload && payload.type === "notify" && payload.message) {
    const level = payload.level || "info"
    const fn = ElMessage[level] || ElMessage.info
    fn(payload.message)
    return
  }
  if (payload && payload.type === "confirm" && payload.message && payload.action) {
    try {
      await ElMessageBox.confirm(payload.message, response.output || payload.action, {
        type: "warning",
        confirmButtonText: t("common.confirm"),
        cancelButtonText: t("common.cancel"),
      })
    } catch {
      if (target?.inline) chat.releaseCommandResultContext(target.tabKey, target.resultContext)
      return
    }
    const sid = target?.sessionId || chat._instanceGraphId || chat._instanceId
    const tab = target?.creatureId || viewActiveTab.value || "root"
    const confirmed = await terrariumAPI.executeCreatureCommand(sid, tab, payload.action, payload.action_args || "")
    await surfaceCommandResult(confirmed, { ...target, sessionId: sid, creatureId: tab })
    return
  }
  if (response.output) {
    ElMessage({ message: response.output, type: "info" })
  }
}

async function triggerClear() {
  if (props.readOnly) return
  if (props.groupId) onGroupFocus()
  try {
    await ElMessageBox.confirm(t("chat.clearConfirm"), t("chat.clearContext"), {
      type: "warning",
      confirmButtonText: t("common.clear"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return // user cancelled
  }
  try {
    const sid = chat._instanceGraphId || chat._instanceId
    const tab = viewActiveTab.value || "root"
    const response = await terrariumAPI.executeCreatureCommand(sid, tab, "clear", "--force")
    await surfaceCommandResult(response)
  } catch (err) {
    console.error("Clear failed:", err)
    ElMessage.error(`Clear failed: ${err?.message || err}`)
  }
}

async function stopTask(jobId, jobName) {
  try {
    const tab = viewActiveTab.value
    const sid = chat._instanceGraphId || chat._instanceId
    await terrariumAPI.stopCreatureTask(sid, tab || "root", jobId)
    const job = chat.runningJobs[jobId]
    if (job) job.cancelling = true
  } catch (err) {
    console.error("Failed to stop task:", err)
  }
}

function onGlobalKeydown(e) {
  if (props.readOnly) return
  if (e.defaultPrevented) return
  if (props.groupId && !isFocusedGroup.value) return
  if (e.key === "Escape" && viewProcessing.value) {
    chat.interrupt(viewActiveTab.value)
  }
}
onMounted(() => {
  window.addEventListener("keydown", onGlobalKeydown)
  nextTick(() => historyExpander.startInitialFill())
})
onUnmounted(() => {
  isPanelDisposed = true
  readingEpoch += 1
  window.removeEventListener("keydown", onGlobalKeydown)
  scrollScheduler.dispose()
  historyExpander.dispose()
  if (scrollStateFrame !== null) cancelAnimationFrame(scrollStateFrame)
})
</script>

<style scoped src="./chat-panel.css"></style>
