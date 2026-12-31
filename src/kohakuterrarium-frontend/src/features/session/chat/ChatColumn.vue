<template>
  <div ref="columnEl" v-text-place="textPlace" class="kt-v2-chatcol h-full min-h-0 flex flex-col relative" :style="[textZoom(textPlace), roomBelow ? { '--kt-v2-room-below': `${roomBelow}px` } : null, overHeight ? { '--kt-over-room': `${overHeight}px` } : null]" :class="{ 'ring-2 ring-inset ring-iolite/30': dragOver, 'kt-v2-chatcol--empty': empty }" @dragenter="onDragEnter" @dragleave="onDragLeave" @dragover="onDragOver" @drop.capture="onDropFile" @drop="onDrop">
    <SideConversationHost :side="composer.sideConversation" />
    <ConversationStrip v-if="strip" :narrow="narrow" />
    <PlaceLine v-if="creature?.works_at" class="kt-v2-line shrink-0 border-b max-h-[45%] overflow-y-auto" :creature="creature" :session-id="ctx.sessionId.value" :only-lost="!!$slots.above" @changed="ctx.refresh()" @choose="ctx.openSettings('workspace')" />
    <div v-if="empty" ref="greetingEl" class="flex-1 min-h-0 flex flex-col items-center overflow-y-auto px-4" :class="$slots.above ? 'pb-2' : 'pb-6'" :style="overHeight ? { paddingBottom: `${overHeight}px` } : null">
      <RoomEmpty v-if="room.channel.value" class="shrink-0" :class="$slots.above ? 'my-auto' : 'mt-auto'" />
      <ChatEmptyHero v-else class="shrink-0" :class="$slots.above ? 'my-auto' : 'mt-auto'" :tab-key="tabKey" />
    </div>
    <ChatTranscript v-else :conversation="conversation" :narrow="narrow" :empty-subtitle="it('chat.getStarted')" :processing="showProcessing" :processing-label="processingLabel" :processing-actions="lineActions" :processing-still="!!outage.line.value" :processing-quiet="silent" :processing-asks="processingLabel === it('chat.processingAsk')" :reconnecting="chat.wsStatus === 'reconnecting' && !(chat.awaitsFirstConnection && opening) && !chat.machineMissing && !addressClosed && !serverSilent" :draw="draw" :below="neverAsked">
      <template v-if="room.channel.value || room.pill.value" #over>
        <RoomScreens v-if="room.channel.value" @shown="viewport.isNearBottom.value && viewport.followAfterSend()" />
        <RoomPill v-if="room.pill.value || newBelow" :has-new="newBelow" @latest="conversation.jumpToLatest" />
        <JumpToLatest v-else :show="!viewport.isNearBottom.value && !viewport.seesEnd.value" @jump="conversation.jumpToLatest" />
      </template>
      <template v-if="!room.channel.value" #end><component :is="form.End" v-if="form" /><StoppedDrives :tab-key="tabKey" @decided="viewport.followAfterSend()" /></template>
    </ChatTranscript>
    <RoomActions v-if="room.menu.value" :key="messageId(room.menu.value.row)" />
    <div class="shrink-0" :class="$slots.above ? 'kt-v2-chrome relative' : ''">
      <EdgeFigure v-if="look && figurePx && $slots.above && !onPhone" :key="tabKey" v-bind="figure" @greeted="wake" @change="ctx.changeLook(creature)" @carried="viewport.notReading()" />
      <div v-if="onPhone" ref="overEl" class="absolute inset-x-0 bottom-full" data-test="over-chat">
        <EdgeFigure v-if="look && figurePx" :key="tabKey" v-bind="figure" @greeted="wake" @change="ctx.changeLook(creature)" @carried="viewport.notReading()" />
        <div class="kt-v2-canvas" :class="{ invisible: !viewport.isNearBottom.value && !empty }">
          <slot name="above" :at-end="viewport.isNearBottom.value" :find="viewport.scrollToMessage" />
          <div class="px-[var(--kt-side,1rem)] max-[239px]:px-2">
            <ConversationError :conversation="conversation" class="mb-1.5" />
            <TurnNotices v-bind="notices" @show-break="room.showBreak" />
            <div ref="overLinesEl" class="kt-over-lines flex flex-col gap-1.5" />
          </div>
        </div>
      </div>
      <slot v-else-if="$slots.above" name="above" :at-end="viewport.isNearBottom.value" :find="viewport.scrollToMessage" />
      <div :class="$slots.above ? ['px-[var(--kt-side,1rem)] max-[239px]:px-2 pt-1.5', room.channel.value ? 'pb-3' : 'pb-2'] : empty ? 'px-4' : 'kt-v2-composer-pad px-4 pb-4'" data-test="v2-composer-area">
        <div ref="composerColumnEl" class="relative w-full" :class="narrow ? '' : 'kt-v2-read'">
          <ConversationError v-if="!onPhone" :conversation="conversation" class="mb-1.5" />
          <TurnNotices v-if="!onPhone" v-bind="notices" @show-break="room.showBreak" />
          <EdgeFigure v-if="look && figurePx && !$slots.above" :key="tabKey" v-bind="figure" @greeted="wake" @change="ctx.changeLook(creature)" @carried="viewport.notReading()" />
          <RoomComposer v-if="room.channel.value" :composer="composer" :tab-key="tabKey" :move-pending="movePending" @pick-file="ctx.openSide('files', { pick: true })" />
          <ChatComposerBar v-else v-model:choosing="choosing" :voice-below="voiceBelow" :composer="composer" :chat="chat" :tab-key="tabKey" :move-pending="movePending" @show-pending="viewport.scrollToMessage" @pick-file="ctx.openSide('files', { pick: true })" />
        </div>
      </div>
    </div>
    <div v-if="empty && !$slots.above" class="flex-1 min-h-0 overflow-y-auto px-4">
      <div ref="voiceBelow" class="w-full pt-1.5" :class="narrow ? '' : 'kt-v2-read'" />
    </div>
    <div v-if="dragOver" class="pointer-events-none absolute inset-0 z-10 flex items-center justify-center">
      <span class="kt-v2-float kt-v2-edge rounded-lg border px-3 py-1.5 kt-text-caption text-iolite dark:text-iolite-light shadow-sm"><span class="i-carbon-attachment mr-1 align-[-2px]" />{{ t("chat.dropHint") }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed, h, nextTick, onActivated, onDeactivated, onMounted, onUnmounted, provide, ref, toRef, useSlots, watch } from "vue"

import { creatureNames } from "@/features/session/model/creatureNames"
import RoomEmpty from "@/features/session/room/RoomEmpty.vue"
import RoomComposer from "@/features/session/room/RoomComposer.vue"
import RoomActions from "@/features/chat/room/RoomActions.vue"
import RoomPill from "@/features/chat/room/RoomPill.vue"
import { provideRoom } from "@/features/chat/room/room"
import { isMine, messageId } from "@/features/chat/room/rows"
import { provideSymbols } from "@/features/markdown/symbols"
import { useGemSymbols } from "@/features/gems/store/useGemSymbols"
import { useStickerMarks } from "@/features/stickers/useStickerMarks"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"
import { figureOfGem, gemOfCreature } from "@/state/gems/ofCreature"
import { situationOf } from "@/features/looks/play/situation"
import EdgeFigure from "@/features/looks/chat/EdgeFigure.vue"
import { useSleep } from "@/features/looks/play/useSleep"
import { lookOf } from "@/features/looks/store/catalog"
import { PHONE_PX, chatPx, looksShown } from "@/features/looks/store/shown"
import { helpersOf } from "@/features/looks/helpers/animals"
import SideConversationHost from "@/features/chat/subagent/SideConversationHost.vue"
import { CREATURE_NAMES_KEY, SENDER_SCOPE_KEY } from "@/features/chat/message/row/senderScope"
import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import RoomScreens from "@/features/session/room/RoomScreens.vue"
import StoppedDrives from "@/features/session/drives/StoppedDrives.vue"
import { provideSessionScreens } from "@/features/chat/tools/screen/sessionScreens"
import { useClusterStore } from "@/state/machines/cluster"
import { recoveryLabel } from "@/features/chat/store/sending/recovery"
import { toolArgsProgressLabel } from "@/features/chat/tools/toolArgsProgress"
import ChatComposerBar from "@/features/session/chat/composer/ChatComposerBar.vue"
import ChatEmptyHero from "@/features/session/chat/empty/ChatEmptyHero.vue"
import PlaceLine from "@/features/worksAt/PlaceLine.vue"
import ConversationStrip from "@/features/session/chat/ConversationStrip.vue"
import TurnChanges from "@/features/chat/changes/TurnChanges.vue"
import TurnNotices from "@/features/session/chat/turn/TurnNotices.vue"
import { endedTurns } from "@/features/chat/column/endedTurns"
import { useConversation } from "@/features/chat/column/useConversation"
import { useMoreAllowed } from "@/features/chat/column/useMoreAllowed"
import { useTranscriptForm } from "@/features/chat/column/transcriptForm"
import { AFTER_LIMIT } from "@/features/chat/message/refused/messageError"
import { sayToChat } from "@/features/chat/widgets/ktui/live/sayMessage"
import { useSpeaker } from "@/features/chat/message/talk/speaker"
import { useTalk } from "@/features/chat/message/talk/talk"
import { AFTER_REFUSAL } from "@/features/chat/message/refused/refusal"
import ChatTranscript from "@/features/chat/column/ChatTranscript.vue"
import ConversationError from "@/features/chat/column/ConversationError.vue"
import JumpToLatest from "@/features/chat/column/JumpToLatest.vue"
import { addReference } from "@/features/files/reference/fileReference"
import { isSavingNote } from "@/features/chat/message/refused/fileNote"
import { DROPPED_REFERENCE } from "@/features/chat/message/messageActions"
import { focusWhenFree } from "@/platform/keyboard/focus/covers"
import { popupOpen } from "@/platform/keyboard/focus/popups"
import { openModel } from "@/features/session/chat/slash/commandPages"
import { useOutage } from "@/features/session/chat/turn/useOutage"
import { useSilence } from "@/features/session/chat/turn/useSilence"
import { useNamedFiles } from "@/features/session/chat/mention/useNamedFiles"
import { commandPages } from "@/features/session/chat/slash/commandPages"
import { useComposerSend } from "@/features/session/chat/composer/useComposerSend"
import { composerFiles } from "@/features/session/model/composerFiles"
import { OVER_CHAT } from "@/features/session/chat/columns/overChat"
import { useOwnHeight } from "@/design/dom/useOwnHeight"
import { useFileDropHint } from "@/features/session/chat/useFileDropHint"
import { carriesFile, droppedFile, handedOverAs } from "@/features/files/reference/fileDrag"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"
import { useReadAnswers } from "@/features/session/chat/useReadAnswers"
import { useSpokenChat } from "@/features/session/chat/useSpokenChat"
import { useQuiet } from "@/features/chat/column/useQuiet"
import { SenderFiles, fileScope, provideConversationFiles, withSenderFiles } from "@/features/session/model/canvas/conversationFiles"
import { provideChanges } from "@/features/session/model/changes/provideChanges"
import { creatureOfTab, creatureState, creatureStatus } from "@/state/sessions/members/creatures"
import { did } from "@/features/pointing/pointing"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { baseName } from "@/state/sessions/saved/historyRows"
import { useFirstMessage } from "@/state/newSession/firstMessage"
import WaitsBelow from "@/features/session/touch/ask/WaitsBelow.vue"
import NeverAsked from "@/features/session/asking/NeverAsked.vue"
import { approvalOf, endedAllAsking } from "@/state/waiting/approval"
import { holdsTurn, isOpenPrompt } from "@/features/questions/open"
import { insertDroppedPaths, useDesktopFileDrop } from "@/platform/desktop/useDesktopFileDrop"
import { useDensity } from "@/platform/device/useDensity"
import { useShellKind } from "@/platform/device/useShellKind"
import { scopeOfStoreId } from "@/platform/scope/useScope"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { useI18n } from "@/platform/i18n/i18n"
import { textSize, textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"
import { addressClosed } from "@/platform/ws/addressClosed"
import { serverSilent } from "@/platform/ws/serverSilent"

/**
 * One chat column of the session: the transcript of the active
 * conversation (or, as `second`, of the one beside it) in a centered reading
 * column and the composer under it; an empty conversation shows a greeting with the composer centered.
 * A channel is a room with its own composer.
 * `narrow` fits it to the Workspace tab's side column; `strip` shows the
 * conversation chips above it where no rail lists them. On a phone the
 * `above` slot (props `atEnd`, `find(messageId)`) lies on the composer, which
 * stays at the bottom, and on the narrow one floats over the end of the conversation with its notices, an approval it shows is only noted in the transcript, and
 * the card at the end of a turn that wrote files leads to their changes. While the session's machine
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
  // Whether the beginning of the conversation names the folder it works in.
  place: { type: Boolean, default: true },
  // Size of the figure on the composer in px, 0 for none; by itself one for the width of the page, unless the user wants none in the chats.
  figureSize: { type: Number, default: undefined },
  // The place whose text size it has (`platform/textSize/places.js`).
  textPlace: { type: String, default: "chat" },
})

// `sent`: a message of the user left, and the conversation goes to its end.
const emit = defineEmits(["sent"])

const ctx = useSessionV2()
const cluster = useClusterStore()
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

const { keptBy } = useSessionTitle({ target: () => instanceId.value })
const pictures = useGemSymbols({
  gem: () => (keptBy.value?.kind === "gem" && keptBy.value.id) || "",
  count: () => chat.messagesByTab?.[tabKey.value]?.length || 0,
})
provideSymbols(pictures)
useStickerMarks(() => (keptBy.value?.kind === "gem" ? { look: creature.value?.look } : null))

const { asksBy, leftBy } = useSessionWaits(ctx)
const room = provideRoom({ ctx, tabKey, touch: useDensity().isCompact, asksBy, leftBy, lands: !props.tab })
// On a phone what the conversation has to say lies over its end, which keeps that room free.
const { isCompact } = useDensity()
const { columns } = useShellKind()
const onPhone = computed(() => isCompact.value && columns.value === 1 && !!slots.above)
const overEl = ref(null)
const overLinesEl = ref(null)
const voiceBelow = ref(null)
const overHeight = useOwnHeight(overEl)
provide(OVER_CHAT, overLinesEl)
const creature = computed(() => creatureOfTab(ctx.instance.value, tabKey.value, chat._rootSourceName))
// Nobody gives the rest of the messages of a creature that left; the composer says that it did.
const conversation = useConversation({ chat, tabKey, instanceId, positions: column.scrollPositions, roomBelow: toRef(props, "roomBelow"), fewRows: props.fewRows, gone: () => composer.gone.value, folder: () => (props.place ? baseName(creature.value?.pwd) : "") })
const { viewport, empty } = conversation
const movePending = computed(() => chat.isWorkspaceMovePending?.(instanceId.value) ?? false)
const speaker = useSpeaker()
const talk = useTalk()
const composer = useComposerSend({ chat, tabKey, instance: ctx.instance, attachments: composerFiles(chat, () => tabKey.value), filesOf: (tab) => composerFiles(chat, () => tab), movePending, pages: commandPages(ctx, tabKey), answering: room.answering, viewing: ctx.viewing, named: useNamedFiles(ctx, tabKey), writeTo: () => talk?.writeTo() || speaker?.value.writeTo || (onPhone.value && creature.value && ctx.instance.value.creatures.length > 1 ? it("guests.placeholder", { name: creature.value.name }) : ""), toldAs: () => speaker?.value.toldAs ?? "session.say", onSent: () => (viewport.followAfterSend(), emit("sent")) })
room.useViewport(viewport)
if (!props.second && !props.tab) useFirstMessage({ chat, tabKey, composer })
watch([viewport.processing, tabKey], ([works, tab], [worked, before]) => worked && !works && tab === before && did(speaker?.value.answeredAs || ""))

const columnEl = ref(null)
const composerColumnEl = ref(null)

watch(empty, (isEmpty) => isEmpty && viewport.detach())
// The chat tab rests its floating dock on the composer while the composer sits at the column bottom.
defineExpose({ composerColumnEl, empty })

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
const silentMachine = computed(() => {
  const machine = chat.machineOfTab?.(tabKey.value) || ""
  return cluster.isSilent(machine) ? machine : ""
})
const unsaved = computed(() => (chat.unsavedByTab?.[tabKey.value] && (viewport.messages.value || []).findLast(isSavingNote)?.note) || null)
const notices = computed(() => ({ instance: ctx.instance.value, tabKey: tabKey.value, rootName: chat._rootSourceName, processing: viewport.processing.value, kept: viewport.messages.value.length > 0 && !chat.awayMachine, unsaved: unsaved.value, machine: chat.machineOfTab?.(tabKey.value) || "", silent: !!silentMachine.value && !streaming.value && !chat.machineMissing }))
const silence = useSilence(tabKey, () => chat)
// Nothing is known of the work while the server does not answer.
const answerWaits = computed(() => Object.values(chat.answersOut || {}).some((answer) => !answer.ended && answer.tab === tabKey.value))
const showProcessing = computed(() => !serverSilent.value && !answerWaits.value && (!!outage.line.value || !!room.workingLine.value || !!recovery.value || (!waitingBelow.value.length && (runningJobs.value > 0 || streaming.value))))
const quiet = useQuiet(
  () => streaming.value,
  () => viewport.tailSignature.value,
)
const processingLabel = computed(() => {
  if (room.channel.value) return room.workingLine.value
  if (outage.line.value) return outage.line.value
  const n = runningJobs.value
  if (recovery.value) return recoveryLabel(recovery.value, n, it)
  if (asked.value) return it("chat.processingAsk")
  if (silentMachine.value) return it("machine.silent", { machine: silentMachine.value })
  if (silence.line.value) return silence.line.value
  const writing = toolArgsProgressLabel(toolArgs.value, it)
  if (writing && !talk) return writing
  if (streaming.value && talk) return talk.doing(viewport.messages.value)
  if (streaming.value && n) return it("chat.processingStreamingBg", { n })
  if (streaming.value && quiet.value) return it("chat.processingStreamingFor", { n: quiet.value })
  if (streaming.value) return it("chat.processingStreaming")
  if (n) return it("chat.processingWaitingBg", { n })
  return it("chat.processing")
})

const { creatureIn } = useSessionNames()
useReadAnswers(chat)
useSpokenChat({
  scope: () => scopeOfStoreId(chat.$id) || "default",
  tabKey: () => tabKey.value,
  name: () => creatureIn(chat._instanceGraphId, creatureNameFor(tabKey.value, chat._rootSourceName)),
  rows: () => viewport.messages.value || [],
  working: () => streaming.value,
  waits: () => asked.value,
  away: () => away.value,
  isChannel: () => Boolean(room.channel.value),
  t: it,
})

// What is being written for the canvas can be watched there.
const pearlHost = usePearlHost()
const watchDraft = computed(() => {
  const key = pearlHost?.draftKey?.(pearlHost.creatureOf(tabKey.value))
  return key && !pearlHost.isShown(key) ? { label: it("pearl.watch"), run: () => pearlHost.show(key) } : null
})

const silent = computed(() => !!silence.line.value && processingLabel.value === silence.line.value)
const lineActions = computed(() => (outage.line.value ? outage.actions.value : silent.value ? silence.actions.value : watchDraft.value ? [watchDraft.value] : []))

// With a look the creature itself stands at the end of the conversation, also when it rests.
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
const figurePx = computed(() => (chatPx.value ? (props.figureSize ?? (props.narrow ? 0 : slots.above ? PHONE_PX : chatPx.value)) : 0))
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
  letters: textSize(props.textPlace),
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

provide(SENDER_SCOPE_KEY, SenderFiles)
provide(
  CREATURE_NAMES_KEY,
  computed(() => creatureNames(ctx.instance.value)),
)
provide(AFTER_REFUSAL, { model: () => openModel(ctx, tabKey.value), compact: () => composer.compact() })
provide(AFTER_LIMIT, useMoreAllowed({ messages: viewport.messages, processing: viewport.processing, sessionId: () => ctx.instance.value?.session_id, creature }))

// The phone has a page for one change, with the others of its turn beside it.
const showChange = (list, at) => ctx.openSide("diff", { ...list[at], list, at })

const nextFrame = () => new Promise((resolve) => requestAnimationFrame(resolve))
/** Open the conversation at a message, or at its end when all from there on fits. */
async function showFrom(id) {
  await viewport.scrollToMessage(id, { block: "start", behavior: "instant" })
  // Rows take their real height once they are in view.
  await nextFrame()
  await nextFrame()
  const el = viewport.viewportEl.value
  const row = el?.querySelector(`[data-message-id="${CSS.escape(String(id))}"]`)
  if (!row) return
  const below = el.scrollHeight - el.scrollTop - (row.getBoundingClientRect().top - el.getBoundingClientRect().top)
  if (below <= el.clientHeight) viewport.followAfterSend()
  else row.scrollIntoView({ block: "start" })
}
const say = (text) => sayToChat(chat, text, it)
/** Where the choices in the words of `message` are kept, as `AssistantText` takes them. */
const uiOf = (message) => message && { uiStore: chat, uiAddress: { tab: tabKey.value, turn: message.turnIndex, branch: message.branchId } }
/** Whether the reader follows the newest words, with nothing in hand there. */
const follows = () => viewport.isNearBottom.value && !viewport.viewportEl.value?.contains(document.activeElement)
const focusComposer = () => focusWhenFree(composer.composerEl.value?.textarea)
const form = useTranscriptForm({ messages: viewport.messages, working: () => viewport.processing.value, whole: () => !conversation.canLoadEarlier.value, show: showFrom, follows, say, uiOf, beside: () => !!ctx.side.value, focus: focusComposer })
const turnEndedBy = endedTurns(viewport.messages, () => viewport.processing.value)

function draw(drawn, message, { lastMessage }) {
  // One line stands for all that are answered there.
  if (answeredBelow(message)) return message === waitingBelow.value.at(-1) ? h(WaitsBelow, { count: waitingBelow.value.length }) : h("span", { hidden: true })
  const row = withSenderFiles(message, drawn)
  if (form) return form.draw([row, ...changesBelow(lastMessage)], message)
  const below = changesBelow(lastMessage)
  return below.length ? [row, ...below] : row
}
const neverAsked = (message) => (endedAllAsking(message) && creature.value ? h(NeverAsked, { question: message.eventId, name: creature.value.name }) : null)
function changesBelow(lastMessage) {
  const turn = turnEndedBy(lastMessage)
  return turn ? [h(TurnChanges, { class: "kt-below-answer", messages: turn, index: turn.length - 1, creature: writer(), show: slots.above ? showChange : null })] : []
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
    composer.interrupt()
  }
}

// The shown column's actions serve the pages and sheets that lie over it.
const columnActions = { composer, compact: () => composer.compact(), clear: () => composer.clear(), focus: focusComposer, toEnd: () => conversation.jumpToLatest(), sendBeside: composer.sendBeside }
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

<style scoped>
/* Messages and composer share one centered reading column of a fixed maximum width: resizing the column changes the empty margins first and reflows the text only once the margins are used up. */
.kt-v2-chatcol {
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
  .kt-v2-read {
    transition: none;
  }
}
.kt-over-lines:has(> *) {
  padding-block: 0.375rem;
}
/* A row for the dock where the chat tab puts it on the composer (`--kt-v2-dock-row`). */
.kt-v2-composer-pad {
  padding-top: var(--kt-v2-dock-row, 0.5rem);
}
</style>
