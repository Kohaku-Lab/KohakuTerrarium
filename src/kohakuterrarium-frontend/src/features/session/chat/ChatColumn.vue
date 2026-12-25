<template>
  <div ref="columnEl" v-text-place="textPlace" class="kt-v2-chatcol h-full min-h-0 flex flex-col relative" :style="[textZoom(textPlace), roomBelow ? { '--kt-v2-room-below': `${roomBelow}px` } : null]" :class="{ 'ring-2 ring-inset ring-iolite/30': dragOver, 'kt-v2-chatcol--empty': empty }" @dragenter="onDragEnter" @dragleave="onDragLeave" @dragover="onDragOver" @drop.capture="onDropFile" @drop="onDrop">
    <SideConversationHost :side="composer.sideConversation" />
    <ConversationStrip v-if="strip" :narrow="narrow" />
    <div v-if="empty" ref="greetingEl" class="flex-1 min-h-0 flex flex-col items-center pb-6 px-4" :class="$slots.above ? 'justify-center' : 'justify-end'">
      <RoomEmpty v-if="room.channel.value" />
      <ChatEmptyHero v-else :tab-key="tabKey" />
    </div>
    <ChatTranscriptSection v-else class="kt-conversation-host kt-v2-transcript flex-1 min-h-0" :class="{ 'kt-v2-transcript--narrow': narrow, 'kt-v2-transcript--room': room.channel.value }" :messages="viewport.windowMessages.value" :message-offset="viewport.windowStart.value" :total-count="viewport.messages.value.length" :previous-message="viewport.windowStart.value > 0 ? viewport.messages.value[viewport.windowStart.value - 1] : null" :empty-title="it('chat.noMessagesYet')" :empty-subtitle="it('chat.getStarted')" :processing="showProcessing && viewport.atEnd.value" :processing-label="processingLabel" :processing-actions="lineActions" :processing-still="!!outage.line.value" :reconnecting="chat.wsStatus === 'reconnecting' && !(chat.awaitsFirstConnection && opening) && !chat.machineMissing && !addressClosed && !serverSilent" :reconnect-label="it('chat.disconnected')" :partial="!!chat.tokenUsage[tabKey]?.partial" :partial-label="t('transcript.partial')" :has-newer="!!pageState?.hasNewer" :newer-label="t('transcript.newer')" :reset-required="!!pageState?.resetRequired" :reset-label="t('transcript.reset')" :can-load-earlier="viewport.windowStart.value > 0 || (viewport.hasOlderHistory.value && earlierState !== 'gone')" :earlier-count="viewport.windowStart.value" :earlier-label="viewport.windowStart.value ? it('chat.showEarlier', { count: viewport.windowStart.value }) : t('transcript.earlier')" :earlier-state="earlierState" :earlier-status="earlierStatus" :retry-label="t('transcript.retry')" :render-message="renderMessage" @load-earlier="viewport.loadEarlier" @reload="reloadHistory" @scroll="viewport.handlers.onScroll" @viewport-ready="viewport.handlers.onViewportReady" @wheel="viewport.handlers.onWheel" @keydown="viewport.handlers.onKeydown" @touchstart="viewport.handlers.onTouchStart" @touchmove="viewport.handlers.onTouchMove">
      <template v-if="!room.channel.value && !pageState?.hasNewer" #end><StoppedDrives :tab-key="tabKey" @decided="viewport.followAfterSend()" /></template>
    </ChatTranscriptSection>
    <Teleport v-if="viewport.viewportEl.value" :to="viewport.viewportEl.value">
      <RoomScreens v-if="room.channel.value" @shown="viewport.isNearBottom.value && viewport.followAfterSend()" />
      <RoomPill v-if="room.channel.value && (room.pill.value || newBelow)" :has-new="newBelow" @latest="jumpToLatest" />
      <JumpToLatest v-else :show="!empty && !viewport.isNearBottom.value" @jump="jumpToLatest" />
    </Teleport>
    <RoomActions v-if="room.menu.value" :key="messageId(room.menu.value.row)" />
    <div class="shrink-0" :class="$slots.above ? 'kt-v2-chrome relative' : ''">
      <EdgeFigure v-if="look && figurePx && $slots.above" :key="tabKey" v-bind="figure" @greeted="wake" @change="ctx.changeLook(creature)" />
      <slot v-if="$slots.above" name="above" :at-end="viewport.isNearBottom.value" :find="viewport.scrollToMessage" />
      <div :class="$slots.above ? 'px-4 pt-1.5 pb-2' : empty ? 'px-4' : 'kt-v2-composer-pad px-4 pb-4'" data-test="v2-composer-area">
        <div ref="composerColumnEl" class="relative w-full" :class="narrow ? '' : 'kt-v2-read'">
          <div v-if="historyError" class="mb-1.5 flex items-center gap-2 kt-text-caption text-coral" role="alert">
            <span class="flex-1 min-w-0 truncate">{{ historyError }}</span>
            <button class="i-carbon-close shrink-0 hover:text-coral-shadow" :title="it('common.close')" @click="historyError = ''" />
          </div>
          <TurnNotices :instance="ctx.instance.value" :tab-key="tabKey" :root-name="chat._rootSourceName" :processing="viewport.processing.value" :kept="viewport.messages.value.length > 0 && !chat.awayMachine" />
          <EdgeFigure v-if="look && figurePx && !$slots.above" :key="tabKey" v-bind="figure" @greeted="wake" @change="ctx.changeLook(creature)" />
          <RoomComposer v-if="room.channel.value" :composer="composer" :tab-key="tabKey" :move-pending="movePending" @pick-file="ctx.openSide('files', { pick: true })" />
          <ChatComposerBar v-else v-model:choosing="choosing" :composer="composer" :chat="chat" :tab-key="tabKey" :move-pending="movePending" @show-pending="viewport.scrollToMessage" @pick-file="ctx.openSide('files', { pick: true })" />
        </div>
      </div>
    </div>
    <div v-if="empty && !$slots.above" class="flex-1 min-h-0" />
    <div v-if="dragOver" class="pointer-events-none absolute inset-0 z-10 flex items-center justify-center">
      <span class="kt-v2-float kt-v2-edge rounded-lg border px-3 py-1.5 kt-text-caption text-iolite dark:text-iolite-light shadow-sm"><span class="i-carbon-attachment mr-1 align-[-2px]" />{{ t("chat.dropHint") }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed, h, nextTick, onActivated, onDeactivated, onMounted, onUnmounted, provide, ref, toRef, useSlots, watch } from "vue"

import { creatureNames } from "@/features/session/model/creatureNames"
import RoomEmpty from "@/features/room/RoomEmpty.vue"
import RoomComposer from "@/features/room/composer/RoomComposer.vue"
import RoomActions from "@/features/room/message/RoomActions.vue"
import RoomPill from "@/features/room/message/RoomPill.vue"
import { provideRoom } from "@/features/room/model/room"
import { isMine, messageId } from "@/features/room/model/rows"
import { provideSymbols } from "@/features/chat/markdown/symbols"
import { useGemSymbols } from "@/features/gems/store/useGemSymbols"
import { useStickerMarks } from "@/features/stickers/useStickerMarks"
import { useSessionTitle } from "@/features/shell/store/useSessionTitle"
import { figureOfGem, gemOfCreature } from "@/features/gems/face/ofCreature"
import { situationOf } from "@/features/looks/play/situation"
import EdgeFigure from "@/features/looks/chat/EdgeFigure.vue"
import { useSleep } from "@/features/looks/play/useSleep"
import { lookOf } from "@/features/looks/store/catalog"
import { PHONE_PX, chatPx, looksShown } from "@/features/looks/store/shown"
import { helpersOf } from "@/features/looks/helpers/animals"
import SideConversationHost from "@/features/chat/subagent/SideConversationHost.vue"
import { startsTurn } from "@/features/chat/message/answers"
import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { CREATURE_NAMES_KEY, SENDER_SCOPE_KEY } from "@/features/chat/message/row/senderScope"
import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import RoomScreens from "@/features/room/RoomScreens.vue"
import StoppedDrives from "@/features/session/chat/StoppedDrives.vue"
import { provideSessionScreens } from "@/features/session/side/screen/sessionScreens"
import { recoveryLabel } from "@/features/chat/store/recovery"
import { toolArgsProgressLabel } from "@/features/chat/tools/toolArgsProgress"
import ChatComposerBar from "@/features/session/chat/ChatComposerBar.vue"
import ChatEmptyHero from "@/features/session/chat/ChatEmptyHero.vue"
import ConversationStrip from "@/features/session/chat/ConversationStrip.vue"
import TurnChanges from "@/features/session/chat/TurnChanges.vue"
import TurnNotices from "@/features/session/chat/TurnNotices.vue"
import { AFTER_REFUSAL } from "@/features/chat/message/row/refusal"
import JumpToLatest from "@/features/session/chat/JumpToLatest.vue"
import { addReference } from "@/features/canvas/pointing/fileReference"
import { DROPPED_REFERENCE } from "@/features/chat/message/messageActions"
import { popupOpen } from "@/platform/keyboard/focus/popups"
import { openModel } from "@/features/session/chat/slash/commandPages"
import { useOutage } from "@/features/session/chat/outage/useOutage"
import { useNamedFiles } from "@/features/session/chat/mention/useNamedFiles"
import { commandPages } from "@/features/session/chat/slash/commandPages"
import { useComposerSend } from "@/features/session/chat/useComposerSend"
import { composerFiles } from "@/features/session/model/composerFiles"
import { useFileDropHint } from "@/features/session/chat/useFileDropHint"
import { carriesFile, droppedFile, handedOverAs } from "@/features/session/model/files/reference/fileDrag"
import { useSpokenChat } from "@/features/session/chat/useSpokenChat"
import { useTranscriptViewport } from "@/features/session/chat/useTranscriptViewport"
import { SenderFiles, fileScope, provideConversationFiles } from "@/features/session/model/files/conversationFiles"
import { provideChanges } from "@/features/session/model/changes/provideChanges"
import { creatureOfTab, creatureState, creatureStatus } from "@/features/session/model/creatures"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"
import { baseName } from "@/features/history/list/historyRows"
import { useFirstMessage } from "@/features/shell/newSession/firstMessage"
import TurnFiles from "@/features/session/touch/files/TurnFiles.vue"
import { endsTurn } from "@/features/session/touch/files/changes"
import WaitsBelow from "@/features/session/touch/ask/WaitsBelow.vue"
import { approvalOf } from "@/features/shell/waiting/approval"
import { holdsTurn, isOpenPrompt } from "@/features/questions/open"
import { insertDroppedPaths, useDesktopFileDrop } from "@/platform/desktop/useDesktopFileDrop"
import ChatTranscriptSection from "@/features/chat/message/row/ChatTranscriptSection"
import { useDensity } from "@/platform/device/useDensity"
import { scopeOfStoreId } from "@/platform/scope/useScope"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { useI18n } from "@/platform/i18n/i18n"
import { textSize, textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"
import { addressClosed } from "@/platform/ws/addressClosed"
import { serverSilent } from "@/platform/ws/serverSilent"

/**
 * One chat column of the session: the transcript of the active
 * conversation (or, as `second`, of the one beside it) in a centered reading
 * column and the composer under it; an empty conversation shows a greeting with the composer centered.
 * A channel is a room (`features/room/`) with its own composer.
 * `narrow` fits it to the Workspace tab's side column; `strip` shows the
 * conversation chips above it where no rail lists them. On a phone the
 * `above` slot (props `atEnd`, `find(messageId)`) lies on the composer, which
 * stays at the bottom, an approval it shows is only noted in the transcript, and
 * the card at the end of a turn that wrote files leads to their pages. While the session's machine
 * is missing, the notice above says so and the reconnect line stays away.
 */
const props = defineProps({
  // px of room under the last message, while a window covers the end.
  roomBelow: { type: Number, default: 0 },
  // The conversation beside the active one instead of the active one.
  second: { type: Boolean, default: false },
  // A conversation of its own choice instead of the active one.
  tab: { type: String, default: "" },
  // One of many conversations on a page: few rows stay ready beyond those shown.
  fewRows: { type: Boolean, default: false },
  narrow: { type: Boolean, default: false },
  strip: { type: Boolean, default: true },
  // Size of the figure on the composer in px, 0 for none; by itself one for the width of the page.
  figureSize: { type: Number, default: undefined },
  // The place whose text size it has (`platform/textSize/places.js`).
  textPlace: { type: String, default: "chat" },
})

const ctx = useSessionV2()
const slots = useSlots()
const chat = ctx.chat
const { t: it } = useI18n()
const t = useV2T()
const tabKey = computed(() => props.tab || (props.second ? chat.secondTab : chat.activeTab) || null)
/** For how long a first connection may take before it is called lost, in ms. */
const OPENING_MS = 3000
const opening = ref(true)
const opened = setTimeout(() => (opening.value = false), OPENING_MS)
onUnmounted(() => clearTimeout(opened))
const column = props.second ? ctx.secondColumn : ctx.column
const instanceId = computed(() => ctx.instance.value?.id || chat._instanceId || null)
provideConversationFiles(ctx, () => tabKey.value)
const writer = () => fileScope(ctx, tabKey.value).creature
provideChanges(writer)
provideSessionScreens(ctx, writer)

watch(
  () => [tabKey.value, chat._instanceGeneration, chat.wsStatus, chat._historyLoaded],
  () => void chat.ensureVisibleHistory(tabKey.value),
  { immediate: true },
)

const { keptBy } = useSessionTitle({ target: () => instanceId.value })
const pictures = useGemSymbols({
  gem: () => (keptBy.value?.kind === "gem" && keptBy.value.id) || "",
  count: () => chat.messagesByTab?.[tabKey.value]?.length || 0,
})
provideSymbols(pictures)
useStickerMarks(() => (keptBy.value?.kind === "gem" ? { look: creature.value?.look } : null))

const room = provideRoom({ ctx, tabKey, touch: useDensity().isCompact, lands: !props.tab })
const viewport = useTranscriptViewport({ chat, tabKey, instanceId, positions: column.scrollPositions, roomBelow: toRef(props, "roomBelow"), fewRows: props.fewRows })
const movePending = computed(() => chat.isWorkspaceMovePending?.(instanceId.value) ?? false)
const composer = useComposerSend({ chat, tabKey, instance: ctx.instance, attachments: composerFiles(chat, () => tabKey.value), filesOf: (tab) => composerFiles(chat, () => tab), movePending, pages: commandPages(ctx, tabKey), answering: room.answering, viewing: ctx.viewing, named: useNamedFiles(ctx, tabKey), onSent: () => viewport.followAfterSend() })
room.useViewport(viewport)
if (!props.second && !props.tab) useFirstMessage({ chat, tabKey, composer })

const columnEl = ref(null)
const composerColumnEl = ref(null)

const pageState = computed(() => (tabKey.value ? chat.historyPageByTab?.[tabKey.value] : null))
// Nobody gives the rest of the messages of a creature that left; the composer says that it did.
const earlierState = computed(() => (viewport.earlierState.value === "failed" && composer.gone.value ? "gone" : viewport.earlierState.value))
const empty = computed(() => chat._historyLoaded && viewport.messages.value.length === 0 && !viewport.processing.value && !pageState.value?.hasOlder && !["loading", "failed", "away", "gone"].includes(earlierState.value))
const earlierStatus = computed(() => {
  const state = earlierState.value
  if (state === "away") return it("machine.keptThere", { machine: chat.machineAwayAt(tabKey.value) })
  const first = !pageState.value?.initialized
  if (state === "loading") return t(first ? "transcript.loading" : "transcript.earlierLoading")
  const error = first && pageState.value?.loadError
  if (state === "failed" && error) return t("transcript.historyFailed", { error })
  if (state === "failed") return t(first ? "transcript.loadFailed" : "transcript.earlierFailed")
  if (state !== "start") return ""
  const folder = baseName(creatureOfTab(ctx.instance.value, tabKey.value, chat._rootSourceName)?.pwd)
  return folder ? t("transcript.startIn", { folder }) : t("transcript.start")
})
watch(empty, (isEmpty) => isEmpty && viewport.detach())
// The chat tab rests its floating dock on the composer while the composer sits at the column bottom.
defineExpose({ composerColumnEl, empty })

const historyError = ref("")
const errorText = (err) => err?.response?.data?.detail || err?.message || String(err)
watch(tabKey, () => (historyError.value = ""))

async function reloadHistory() {
  historyError.value = ""
  try {
    await viewport.reloadHistory()
  } catch (err) {
    historyError.value = t("transcript.historyFailed", { error: errorText(err) })
  }
}

/** Go to the newest message, fetching it first when the loaded page of history ends before it. */
async function jumpToLatest() {
  historyError.value = ""
  try {
    if (pageState.value?.hasNewer) await chat.refreshHistoryHead(tabKey.value)
  } catch (err) {
    historyError.value = t("transcript.historyFailed", { error: errorText(err) })
  }
  viewport.followAfterSend()
}

const runningJobs = computed(() => chat.runningJobCountForTab(tabKey.value))
const recovery = computed(() => chat.modelRecoveryForTab?.(tabKey.value))
const toolArgs = computed(() => chat.toolArgsProgressForTab?.(tabKey.value) || null)
const streaming = computed(() => viewport.processing.value && chat.viewsRunningBranch(tabKey.value))
const away = computed(() => !!chat.machineAwayAt?.(tabKey.value))
const asked = computed(() => !room.channel.value && !away.value && (viewport.messages.value || []).some(holdsTurn))
// On a phone an approval has its own line in the transcript.
const answeredBelow = (message) => !!slots.above && !away.value && isOpenPrompt(message) && !!approvalOf(message)
const waitingBelow = computed(() => (viewport.messages.value || []).filter(answeredBelow))
const outage = useOutage(
  ctx.instance,
  tabKey,
  () => chat,
  (tab) => openModel(ctx, tab),
)
// Nothing is known of the work while the server does not answer.
const answerWaits = computed(() => Object.values(chat.answersOut || {}).some((answer) => !answer.ended && answer.tab === tabKey.value))
const showProcessing = computed(() => !serverSilent.value && !answerWaits.value && (!!outage.line.value || !!room.workingLine.value || !!recovery.value || (!waitingBelow.value.length && (runningJobs.value > 0 || streaming.value))))
const processingLabel = computed(() => {
  if (room.channel.value) return room.workingLine.value
  if (outage.line.value) return outage.line.value
  const n = runningJobs.value
  if (recovery.value) return recoveryLabel(recovery.value, n, it)
  if (asked.value) return it("chat.processingAsk")
  const writing = toolArgsProgressLabel(toolArgs.value, it)
  if (writing) return writing
  if (streaming.value && n) return it("chat.processingStreamingBg", { n })
  if (streaming.value) return it("chat.processingStreaming")
  if (n) return it("chat.processingWaitingBg", { n })
  return it("chat.processing")
})

useSpokenChat({
  scope: () => scopeOfStoreId(chat.$id) || "default",
  tabKey: () => tabKey.value,
  name: () => creatureNameFor(tabKey.value, chat._rootSourceName),
  rows: () => viewport.messages.value || [],
  working: () => streaming.value,
  isChannel: () => Boolean(room.channel.value),
  t: it,
})

// What is being written for the canvas can be watched there.
const pearlHost = usePearlHost()
const watchDraft = computed(() => {
  const key = pearlHost?.draftKey?.(pearlHost.creatureOf(tabKey.value))
  return key && !pearlHost.isShown(key) ? { label: it("pearl.watch"), run: () => pearlHost.show(key) } : null
})

const lineActions = computed(() => (outage.line.value ? outage.actions.value : watchDraft.value ? [watchDraft.value] : []))

// With a look the creature itself stands at the end of the conversation, also when it rests.
const creature = computed(() => creatureOfTab(ctx.instance.value, tabKey.value, chat._rootSourceName))
const look = computed(() => (looksShown.value && !room.channel.value && lookOf(creature.value?.look)) || null)
const helpers = computed(() => helpersOf(chat.runningJobs, tabKey.value))
const workState = computed(() => {
  if (asked.value) return "waiting"
  if (showProcessing.value) return "processing"
  const rests = creatureState(creatureStatus(creature.value), false)
  return rests === "idle" && viewport.messages.value.at(-1)?.role === "error" ? "failed" : rests
})
const { holds, sleep } = figureOfGem(() => gemOfCreature(ctx.instance.value?.id, creature.value?.creature_id))
const { asleep, wake } = useSleep(() => ["idle", "failed"].includes(workState.value), sleep)
const situation = computed(() => situationOf(workState.value, asleep.value))
const figurePx = computed(() => props.figureSize ?? (props.narrow ? 0 : slots.above ? PHONE_PX : chatPx.value))
const greetingEl = ref(null)
// Whether something lies open over the message box.
const choosing = ref(false)
const figure = computed(() => ({
  covered: choosing.value,
  changes: ctx.canChangeLook(creature.value),
  look: look.value,
  situation: situation.value,
  stopped: !!chat.stoppedByTab[tabKey.value],
  holds: holds.value,
  helpers: helpers.value,
  // The figure has a size of its own, whatever that of the text around it.
  size: figurePx.value / textSize(props.textPlace),
  transcript: viewport.viewportEl.value,
  greeting: greetingEl.value,
  reading: !empty.value && !viewport.isNearBottom.value,
}))

// Whether a creature wrote to the channel while the reader was further up.
const newBelow = ref(false)
watch([tabKey, viewport.isNearBottom], ([tab, near], [before] = []) => (near || tab !== before) && (newBelow.value = false))
watch(
  () => room.rows.value.at(-1),
  (last, before) => {
    if (last && before && last !== before && room.rows.value.includes(before) && !isMine(last) && !viewport.isNearBottom.value) newBelow.value = true
  },
)

const detailPending = ref(null)
async function loadHistoryDetail(key) {
  if (detailPending.value !== null) return
  detailPending.value = key
  historyError.value = ""
  try {
    await chat.loadHistoryRecord(tabKey.value, key)
  } catch (err) {
    historyError.value = t("transcript.historyFailed", { error: errorText(err) })
  } finally {
    detailPending.value = null
  }
}

provide(SENDER_SCOPE_KEY, SenderFiles)
provide(
  CREATURE_NAMES_KEY,
  computed(() => creatureNames(ctx.instance.value)),
)
provide(AFTER_REFUSAL, { model: () => openModel(ctx, tabKey.value), compact: () => composer.compact() })

const withSenderFiles = (message, row) => (message.sender ? h(SenderFiles, { sender: message.sender }, { default: () => row }) : row)

// The last answer is one only when it is finished.
const lastTurnAt = computed(() => (viewport.messages.value || []).findLastIndex(startsTurn))
const isWritten = (index) => !streaming.value || index < lastTurnAt.value

function renderMessage(message, context) {
  // One line stands for all that are answered there.
  if (answeredBelow(message)) return message === waitingBelow.value.at(-1) ? h(WaitsBelow, { count: waitingBelow.value.length }) : h("span", { hidden: true })
  const row = withSenderFiles(
    message,
    h(ChatMessage, {
      message,
      prevMessage: context.previousMessage,
      isFirst: context.isFirst,
      messageIdx: context.absoluteIndex,
      isLastAssistant: context.isLastAssistant,
      endsAnswer: context.endsAnswer && isWritten(context.absoluteIndex),
      tabId: tabKey.value,
    }),
  )
  const details = message._historyDetails || []
  const messages = viewport.messages.value
  const written = endsTurn(messages, context.absoluteIndex, viewport.processing.value) ? h(slots.above ? TurnFiles : TurnChanges, { class: "kt-below-answer", messages, index: context.absoluteIndex, creature: writer() }) : null
  if (!details.length && !written) return row
  return h("div", { class: "flex flex-col" }, [
    ...details.map((key) =>
      h(
        "button",
        {
          key: `history-detail:${key}`,
          "data-history-detail": key,
          disabled: detailPending.value !== null,
          class: "self-start kt-text-caption text-iolite hover:underline",
          onClick: () => loadHistoryDetail(key),
        },
        it("sessionViewer.detail.title"),
      ),
    ),
    row,
    written,
  ])
}

const {
  dragOver,
  handlers: { onDragEnter, onDragLeave, onDragOver, onDrop },
} = useFileDropHint((dropped) => composer.composerEl.value?.addFiles?.(dropped, undefined, "drop"))

// A file of the workspace is pointed at, also when it lands on the composer.
function onDropFile(event) {
  if (!carriesFile(event) || movePending.value || event.target.closest?.(".message-edit-form")) return
  event.preventDefault()
  pointAt(droppedFile(event))
}
const labelOf = (file) => (file?.path && tabKey.value ? composer.named.label(file.path, file.machine) : null)
function pointAt(file) {
  const label = labelOf(file)
  if (!label) return
  addReference(composer.attachments, label)
  nextTick(() => composer.composerEl.value?.focus())
}
// The box of an edited message takes such a file itself.
provide(DROPPED_REFERENCE, ({ event, paths }) => labelOf(event ? droppedFile(event) : handedOverAs(paths)))

useDesktopFileDrop(columnEl, {
  enabled: () => !!tabKey.value && !movePending.value,
  onHover: (value) => (dragOver.value = value),
  onPaths: (paths) => {
    const file = handedOverAs(paths)
    if (file) return pointAt(file)
    const box = composer.composerEl.value?.textarea
    const { text, caret } = insertDroppedPaths(composer.inputText.value, paths, box?.selectionStart, box?.selectionEnd)
    composer.inputText.value = text
    composer.onInputChanged()
    nextTick(() => {
      box?.focus()
      box?.setSelectionRange(caret, caret)
    })
  },
})

function onGlobalKeydown(e) {
  if (!e.defaultPrevented && e.key === "Escape" && !popupOpen() && ctx.focused.value && ctx.secondFocused.value === props.second && viewport.processing.value) {
    e.preventDefault()
    chat.interrupt(tabKey.value)
  }
}

// The shown column's actions serve the pages and sheets that lie over it.
const columnActions = { composer, compact: () => composer.compact(), clear: () => composer.clear(), focus: () => composer.composerEl.value?.focus(), toEnd: jumpToLatest, sendBeside: composer.sendBeside }
const listen = () => {
  window.addEventListener("keydown", onGlobalKeydown)
  column.actions.value = columnActions
}
const unlisten = () => {
  window.removeEventListener("keydown", onGlobalKeydown)
  if (column.actions.value === columnActions) column.actions.value = null
}
onMounted(listen)
onActivated(listen)
onDeactivated(unlisten)
onUnmounted(unlisten)
</script>

<style scoped src="@/features/session/chat/transcriptColumn.css"></style>
<style scoped>
/* Messages and composer share one centered reading column of a fixed maximum width: resizing the column changes the empty margins first and reflows the text only once the margins are used up. */
.kt-v2-chatcol {
  --kt-v2-read-width: 58rem;
  container-type: inline-size;
}
.kt-v2-read {
  max-width: var(--kt-v2-read-width);
  margin-right: auto;
  /* Beside the messages, which an open window can move left. */
  margin-left: clamp(0px, 100% - 0.25rem - min(100%, var(--kt-v2-read-width)) - var(--kt-v2-covered, -1rem), 50% - min(100%, var(--kt-v2-read-width)) / 2);
  transition: margin-left 0.18s ease;
}
/* The composer in the middle of an empty chat stays where it is. */
.kt-v2-chatcol--empty {
  --kt-v2-covered: -1rem;
}
@media (prefers-reduced-motion: reduce) {
  .kt-v2-read,
  .kt-v2-transcript :deep(.kt-conversation-list) {
    transition: none;
  }
}
/* A row for the dock where the chat tab puts it on the composer (`--kt-v2-dock-row`). */
.kt-v2-composer-pad {
  padding-top: var(--kt-v2-dock-row, 0.5rem);
}
.kt-v2-transcript--narrow :deep(.kt-conversation-list) {
  max-width: none;
  margin-left: 0;
  padding-inline: 0;
}
/* The rows of a channel set their own distances. */
.kt-v2-transcript--room :deep(.kt-conversation-list) {
  gap: 0;
}
.kt-v2-transcript--room :deep(.kt-transcript-message-anchor) {
  margin-bottom: 0;
}
.kt-v2-transcript--room :deep(.kt-transcript-processing) {
  padding: 0.875rem 0 0;
}
@media (pointer: coarse) {
  .kt-v2-transcript--room :deep(.kt-transcript-viewport) {
    padding-inline: 0;
  }
  .kt-v2-transcript--room :deep(.kt-conversation-list) {
    --slide-most: 0rem;
    padding-inline: 1rem;
  }
}
</style>
