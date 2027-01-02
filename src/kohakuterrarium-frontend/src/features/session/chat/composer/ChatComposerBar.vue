<template>
  <div class="kt-tap relative flex flex-col gap-1.5" :data-control="isAtWork ? null : speaker?.toldAs === 'studio.say' ? 'studio.say' : speaker?.answeredAs === 'studio.try-say' ? 'studio.try-say' : 'session.say'">
    <Teleport :to="over" :disabled="!over">
      <AnswersOut :chat="chat" :tab="tabKey || ''" />
      <UnheardNote v-if="guest" :name="guest.name" :row="guestRow" />
      <div v-if="queue.length" class="flex flex-col gap-1.5">
        <template v-for="qm in visibleQueue" :key="qm.id">
          <WaitingEventRow v-if="qm.waitingEvent" :row="qm" />
          <div v-else class="flex items-center gap-2 px-3 py-1.5 kt-v2-b rounded-lg bg-amber/5 border border-amber/20 kt-text-body" :class="{ 'opacity-50': qm.cancelling }">
            <span class="i-carbon-time text-amber/60 kt-text-body shrink-0" />
            <QueueEdit v-if="editingId === qm.eventId" :message="qm" :chat="chat" :tab="tabKey || ''" :save-file="attachmentSaver(chat, tabKey)" @save="(parts) => saveEdit(qm, parts)" @cancel="editingId = null" />
            <template v-else>
              <AnsweredQuote v-if="answeredBy(qm)" class="!w-auto max-w-1/3" :quote="answeredBy(qm)" :tab="tabKey || ''" one-line />
              <QueueFiles :message="qm" />
              <span class="text-warm-500 truncate flex-1">{{ qm.content }}</span>
              <span v-if="qm.undelivered" class="text-coral-shadow dark:text-coral-light kt-text-caption shrink-0" :title="it('machine.undeliveredHint', { machine: qm.waitsFor })" data-test="queue-undelivered">{{ it("machine.undelivered") }}</span>
              <span v-else-if="qm.waitsFor" class="text-warm-500 kt-text-caption shrink-0" :title="it('machine.waitsForHint', { machine: qm.waitsFor })" data-test="queue-waits">{{ it("machine.waitsFor", { machine: qm.waitsFor, time: momentLabel(qm.waitsSince, locale) }) }}</span>
              <span v-else-if="qm.awaitsLink" class="text-warm-500 kt-text-caption shrink-0" :title="it('chat.awaitsLinkHint')" data-test="queue-awaits-link">{{ it("chat.awaitsLink") }}</span>
              <span v-else-if="qm.unsent" class="text-coral-shadow dark:text-coral-light kt-text-caption shrink-0" :title="it('chat.unsentHint')" data-test="queue-unsent">{{ it("chat.unsent") }}</span>
              <span v-else class="text-warm-500 kt-text-caption shrink-0">{{ it("chat.queued") }}</span>
              <!-- For a finger each of the buttons is as large as the room around it. -->
              <span class="shrink-0 flex items-center gap-2 [@media(pointer:coarse)]:gap-7 [@media(pointer:coarse)]:pl-3">
                <button v-if="qm.unsent && reachable(qm)" class="i-carbon-send text-warm-400 hover:text-iolite kt-text-body shrink-0" :title="it('chat.unsentSend')" :aria-label="it('chat.unsentSend')" :disabled="qm.cancelling" data-test="queue-send-unsent" @click="chat.sendUnsentMessage(tabKey, qm.eventId)" />
                <button v-else-if="reachable(qm) && !qm.awaitsLink" class="i-carbon-send text-warm-400 hover:text-iolite kt-text-body shrink-0" :title="it('chat.queueSendNow')" :aria-label="it('chat.queueSendNow')" :disabled="qm.cancelling" @click="chat.interrupt(tabKey, { sendNow: qm.eventId })" />
                <button v-if="!qm.locked && reachable(qm)" class="i-carbon-edit text-warm-400 hover:text-iolite kt-text-body shrink-0" :title="it('chat.queueEdit')" :disabled="qm.cancelling" @click="editingId = qm.eventId" />
                <button v-if="qm.waitsFor || reachable(qm)" class="i-carbon-close text-warm-400 hover:text-coral kt-text-body shrink-0" :title="it(qm.waitsFor || qm.unsent || qm.awaitsLink ? 'machine.takeBack' : 'chat.queueCancel')" :disabled="qm.cancelling" @click="cancelQueued(qm)" />
              </span>
            </template>
          </div>
        </template>
        <button v-if="queue.length > QUEUE_VISIBLE" class="self-start kt-text-body text-amber-shadow dark:text-amber-light hover:underline" @click="queueExpanded = !queueExpanded">
          {{ queueExpanded ? it("chat.queueCollapse") : it("chat.queueShowMore", { count: waitingCount(queue.slice(QUEUE_VISIBLE)) }) }}
        </button>
      </div>

      <div v-if="pendingCount" class="flex items-center gap-2 px-2.5 py-1.5 kt-v2-b rounded-lg bg-amber/10 border border-amber/30 kt-text-caption">
        <span :class="ASKS_SIGN" />
        <span class="text-amber-shadow dark:text-amber-light">{{ it("chat.pendingBanner", { count: pendingCount }) }}</span>
        <button class="ml-auto text-amber-shadow dark:text-amber-light hover:underline" @click="emit('show-pending', pending[pending.length - 1].id)">{{ t("composer.pendingShow") }}</button>
      </div>

      <template v-if="!onPhone"><ViewingLine v-if="composer.viewing && !guest" :viewing="composer.viewing" /></template>
      <p v-if="movePending" class="kt-text-caption text-amber-shadow dark:text-amber-light" role="status">{{ it(PROJECT_MOVE_HINT) }}</p>
      <ReadingLine v-if="!talk || !talk.on.value || readingProblem" />
      <Teleport v-if="hears && !talk.on.value && !speaks" :to="voiceBelow" :disabled="!voiceBelow">
        <VoiceLine :voice="voice" />
      </Teleport>
      <ConversationLine v-if="talk" :talk="talk" :name="creatureNameFor(tabKey || '', chat._rootSourceName)" :works="composer.processing.value" />
    </Teleport>
    <div :class="onPhone ? 'kt-phone-card' : 'contents'" :data-speaks="speaks || null">
      <template v-if="onPhone">
        <VoiceLine v-if="speaks" class="kt-in-card" :voice="voice" />
        <ViewingLine v-if="composer.viewing && !guest" class="pl-3 pt-1" :viewing="composer.viewing" />
      </template>
      <ReplyBar v-if="room?.replying.value" class="pl-2.5 pr-1.5" @drop="room.dropReply">
        <AnsweredQuote :quote="room.replying.value" :tab="tabKey || ''" jumps @jump="room.goToAnswered(room.replying.value)" />
      </ReplyBar>
      <ChatComposer :ref="setComposerEl" v-model="inputText" v-model:attachments="attachments" :disabled="movePending" :allow-interrupt-when-disabled="movePending" :processing="composer.processing.value" :compact-mode="isCompact" :host-attach="isCompact" :show-context-actions="!isCompact && !guest" :managed-submit="true" :placeholder="composer.placeholder.value" :labels="composer.labels.value" aria-autocomplete="list" :aria-expanded="slash.open.value || pick.open.value" :aria-controls="pick.open.value ? mentionsId : slashMenuId" :aria-activedescendant="pick.open.value ? `${mentionsId}-${pick.selected.value}` : slash.activeDescendant.value" input-role="combobox" :attachment-transform="composer.transformAttachment" :pasted-files-text="pastedPaths" :paste-context="JSON.stringify([chat._instanceId, chat._instanceGeneration, chat._instanceGraphId, tabKey])" @attach="attaching = true" @submit="send" @interrupt="interrupt" @compact="composer.compact" @clear="composer.clear" @error="composer.onAttachmentError" @input="onInput" @keydown="onKeydown" @focus="slash.reopen()" @blur="pick.close" @keyup="pick.look" @click="pick.look">
        <template v-if="onPhone" #attach><AddFolder :more="more" :disabled="movePending" @files="attachFiles" /></template>
        <template v-if="onPhone" #toolbar>
          <VoiceButton v-if="hears" :voice="voice" :class="TOOL" :disabled="movePending" :takes-keys="takesKeys" />
          <GuestPresence v-if="guest" class="px-2 kt-text-caption text-warm-500" :row="guestRow" @stop="stopGuest" @leave="removeGuest" />
          <span v-else ref="chipEl" class="kt-phone-model min-w-0 flex"><PhoneModelChip :tab-key="tabKey" bare /></span>
          <span class="flex-1" />
          <ChatFolder :tab-key="tabKey" :composer="composer" :model-outside="() => !!chipEl?.offsetWidth" />
        </template>
        <template v-else #toolbar>
          <VoiceButton v-if="hears" :voice="voice" :class="TOOL" :disabled="movePending" :takes-keys="takesKeys" />
          <ConversationButton v-if="talk && (talkOffered || talk.on.value)" :talk="talk" :class="TOOL" :disabled="movePending" />
          <StickerButton v-if="!guest" v-model:open="choosing" :class="{ 'gives-way': isCompact }" class="shrink-0 -mr-1 [@media(pointer:coarse)]:!mr-0 text-warm-500" :disabled="movePending" />
          <GuestPresence v-if="guest" class="px-2 kt-text-caption text-warm-500" :row="guestRow" @stop="stopGuest" @leave="removeGuest" />
          <PhoneModelChip v-else-if="isCompact" :tab-key="tabKey" />
          <template v-else><ComposerModelPicker :tab-key="tabKey" /><ComposerAsking :tab-key="tabKey" /></template>
          <ActionButtons target="composer" :context="composerActionContext" :button-class="TOOL" icon-class="kt-text-body" />
          <span ref="rowSpace" class="flex-1" />
          <ComposerContextMeter v-if="!guest" :tab-key="tabKey" />
        </template>
        <template #suggestions><SlashCommandMenu :id="slashMenuId" :open="slash.open.value" :loading="slash.loading.value" :error="slash.error.value" :entries="slash.entries.value" :selected-index="slash.selectedIndex.value" @choose="composer.pick($event)" @select-index="slash.selectedIndex.value = $event" /><MentionList v-if="pick.open.value" :options="pick.options.value" :word="pick.word.value" :selected="pick.selected.value" :list-id="mentionsId" @choose="pick.choose" @select="pick.selected.value = $event" /></template>
        <template #attachment-icon="{ attachment }"><AttachmentMark :attachment="attachment" /></template>
        <template #attachment-name="{ attachment }"><PointedName :attachment="attachment" :tab="tabKey || ''" /></template>
        <template #attachments-note><GivenNotes :attachments="attachments" :chat="chat" :tab="tabKey || ''" /></template>
        <template #remove-icon><span class="i-carbon-close" /></template>
        <template #file-icon><span class="i-carbon-add" /></template>
        <template #image-icon><span class="i-carbon-image" /></template>
        <template #more-icon><span class="i-carbon-add" /></template>
        <template #compact-icon><span class="i-carbon-collapse-all" /></template>
        <template #clear-icon><span class="i-carbon-clean" /></template>
        <template #stop-icon><span class="i-carbon-stop-filled" /></template>
        <template #send-icon><span class="i-carbon-send points-right" /></template>
      </ChatComposer>
    </div>
    <StickerPicker v-if="choosing" @send="(text) => composer.sendBeside(text, [])" @close="choosing = false" />
    <AttachSheet v-if="attaching" project :stickers="!guest" :commands="!inputText.trim()" @close="attaching = false" @files="attachFiles" @project="pickInProject" @command="startCommand" @stickers="((attaching = false), (choosing = true))" />
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed, defineAsyncComponent, inject, nextTick, onBeforeUnmount, ref, useId, watch } from "vue"

import { ASKS_SIGN } from "@/design/signs"
import PointedName from "@/features/canvas/pointing/PointedName.vue"
import { addReference } from "@/features/files/reference/fileReference"
import SlashCommandMenu from "@/features/chat/composer/slash/SlashCommandMenu.vue"
import { attachmentSaver } from "@/features/chat/composer/attachmentSaver"
import { sayNotTakenBack } from "@/features/cluster/away/notTakenBack"
import GuestPresence from "@/features/symbionts/guests/GuestPresence.vue"
import { guestErrorText, guestsAPI } from "@/features/symbionts/guests/guestsApi"
import UnheardNote from "@/features/symbionts/guests/UnheardNote.vue"
import { useGuest } from "@/features/symbionts/guests/useGuest"
import AnsweredQuote from "@/features/chat/room/answering/AnsweredQuote.vue"
import ReplyBar from "@/features/chat/room/answering/ReplyBar.vue"
import { useRoom } from "@/features/chat/room/room"
import { splitAnswered } from "@/state/message/answered"
import WaitingEventRow from "@/features/chat/message/row/WaitingEventRow.vue"
import { momentLabel } from "@/state/machines/useMachineTexts"
import { firstMessageOf } from "@/state/newSession/firstMessage"
import { isOpenQuestion } from "@/state/message/widgetModel"
import AnswersOut from "@/features/questions/AnswersOut.vue"
import ComposerContextMeter from "@/features/session/chat/composer/ComposerContextMeter.vue"
import ComposerModelPicker from "@/features/session/chat/composer/ComposerModelPicker.vue"
import AttachmentMark from "@/features/chat/composer/AttachmentMark.vue"
import { useSpeaker } from "@/features/chat/message/talk/speaker"
import ComposerAsking from "@/features/session/asking/ComposerAsking.vue"
import MentionList from "@/features/session/chat/mention/MentionList.vue"
import { useMentionPick } from "@/features/session/chat/mention/useMentionPick"
import QueueEdit from "@/features/session/chat/composer/QueueEdit.vue"
import QueueFiles from "@/features/session/chat/composer/QueueFiles.vue"
import ViewingLine from "@/features/session/chat/composer/ViewingLine.vue"
import { findSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import StickerButton from "@/features/stickers/StickerButton.vue"
import { useVoiceInput } from "@/features/voice/hearing/useVoiceInput"
import ConversationButton from "@/features/voice/conversation/ConversationButton.vue"
import ConversationLine from "@/features/voice/conversation/ConversationLine.vue"
import { talkOffered } from "@/features/voice/prefs"
import { readingProblem } from "@/features/voice/reading/reader"
import { useTalking } from "@/features/session/chat/composer/useTalking"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import VoiceButton from "@/features/voice/hearing/VoiceButton.vue"
import VoiceLine from "@/features/voice/hearing/VoiceLine.vue"
import ReadingLine from "@/features/voice/reading/ReadingLine.vue"
import AddFolder from "@/features/chat/composer/AddFolder.vue"
import AttachSheet from "@/features/chat/composer/AttachSheet.vue"
import ChatFolder from "@/features/session/phone/folder/ChatFolder.vue"
import { OVER_CHAT } from "@/features/session/chat/columns/overChat"
import PhoneModelChip from "@/features/session/phone/PhoneModelChip.vue"
import { useGiveWay } from "@/design/dom/useGiveWay"
import { useDensity } from "@/platform/device/useDensity"
import { useShellKind } from "@/platform/device/useShellKind"
import { pastedPaths } from "@/platform/desktop/useDesktopFileDrop"
import { actionsFor, runAction } from "@/ext/kinds/actions/actions"
import ActionButtons from "@/ext/kinds/actions/ActionButtons.vue"
import ChatComposer from "@/features/chat/composer/ChatComposer.vue"
import GivenNotes from "@/features/chat/composer/GivenNotes.vue"
import { useStopBesideSend } from "@/features/chat/composer/useStopBesideSend"
import { handleSlashKeydown } from "@/features/chat/composer/slash/slashKeyboard"
import { useI18n } from "@/platform/i18n/i18n"
import { PROJECT_MOVE_HINT } from "@/state/sessions/projects/projectMove"
import { waitingCount, waitingRows } from "@/features/chat/store/inbound/waitingEvents"

/**
 * The v2 composer: queued messages and other events that wait for the creature, the pending-question banner, and the
 * chat composer with the message that is being answered over it, the slash menu, the model pill, whether the creature asks
 * before changes, and the context meter in its toolbar. On touch the pill is the model chip and compact /
 * clear live in the session menu. On a phone the box is one card of two rows, the text and under it the plus, speaking, the model,
 * the folder of what goes on, and sending; a quote, the open file and what is attached stand in it with the text, and what the
 * conversation has to say floats over the end of the chat (`overChat.js`). State and actions come from the
 * column's `useComposerSend` (the `composer` prop). Emits `show-pending`
 * with the newest unanswered question's message id, and `pick-file` to choose
 * a file of the project to point at. An `@` lists files by name.
 */
const props = defineProps({
  voiceBelow: { type: Object, default: null },
  movePending: { type: Boolean, default: false },
  composer: { type: Object, required: true },
  chat: { type: Object, required: true },
  tabKey: { type: String, default: null },
})
const emit = defineEmits(["show-pending", "pick-file"])
// Whether the stickers are open.
const choosing = defineModel("choosing", { type: Boolean, default: false })

const StickerPicker = defineAsyncComponent(() => import("@/features/stickers/StickerPicker.vue"))
const QUEUE_VISIBLE = 5
const { t: it, locale } = useI18n()
const speaker = useSpeaker()
/** A guide in Studio waits with the box until all that was said is answered. */
const isAtWork = computed(() => !!speaker?.value && (speaker.value.works || !!firstMessageOf(props.chat) || props.composer.sending.value || props.composer.processing.value))
const t = useV2T()
const { isCompact } = useDensity()
const { columns } = useShellKind()
// The phone has a box of two rows: the text, and under it one row with two folders.
const onPhone = computed(() => isCompact.value && columns.value === 1)
const over = inject(OVER_CHAT, null)
const chipEl = ref(null)
const guest = computed(() => props.composer.guest?.value || null)
const sessionId = () => props.chat._instanceGraphId || props.chat._instanceId
const { row: guestRow, look: lookAtGuest } = useGuest(sessionId, () => guest.value?.creature_id)
// What was just written is heard at once or not, which the next look tells.
watch(
  () => guest.value && props.chat.messagesByTab?.[props.tabKey]?.length,
  (now, before) => now > before && lookAtGuest(),
)
const session = findSessionV2()
const guestCall = (work) => work.catch((err) => ElMessage.error(guestErrorText(it, err)))
const stopGuest = () => guestCall(props.chat.send(it("guests.stopText"), { tab: props.tabKey, beside: true }))
const removeGuest = () =>
  guestCall(
    (async () => {
      const tab = props.tabKey
      await guestsAPI.remove(sessionId(), guest.value.creature_id)
      session?.leaveConversation(tab)
      await session?.refresh()
    })(),
  )
const { slash, inputText, attachments, composerEl } = props.composer
const setComposerEl = (el) => (composerEl.value = el)
// The name of the model is the last thing in the row to be cut; on a phone the stickers are also behind the plus.
const rowSpace = ref(null)
useGiveWay(() => rowSpace.value?.parentElement, ["titles", "options", "asking", "figures", "provider", "stickers"])
const room = useRoom()
const box = { focus: () => composerEl.value?.textarea?.focus({ preventScroll: true }) }
room?.useComposer(box)
onBeforeUnmount(() => room?.useComposer(null))
/** What a queued message answers; one that this page did not send brings it from the server. */
const answeredBy = (qm) => qm.quote || splitAnswered(qm.rawContent).quote
// The grey and the hover of the buttons beside it; in the dark one that is on is lighter under the pointer.
const TOOL = "w-7 h-7 flex items-center justify-center rounded-md shrink-0 text-[var(--kc-idle)] hover:text-[var(--kc-iolite)] dark:[&.is-on]:hover:text-iolite-light hover:bg-iolite/10"
const hears = !!props.composer.writeSpoken
const voice = hears && useVoiceInput({ place: props.composer.draftKey, names: props.composer.spokenOf, write: props.composer.writeSpoken })
const talk = hears && useTalking(props)
watch(
  () => talk && talk.on.value,
  (on, before) => before && !on && voice.showKept(),
)
/** On a phone what is being said takes the place of the text, as long as there is none. */
const speaks = computed(() => onPhone.value && hears && !(talk && talk.on.value) && !inputText.value && ["opening", "recording", "writing"].includes(voice.state.value))
/** The keys go to the box that has the cursor, else to that of the conversation used last. */
const takesKeys = () => (document.activeElement?.tagName === "TEXTAREA" ? document.activeElement === composerEl.value?.textarea : !!session?.focused.value && session.column.actions.value?.composer === props.composer)
const attaching = ref(false)
const slashMenuId = `v2-slash-menu-${useId()}`
const mentionsId = `v2-mentions-${useId()}`
const { named } = props.composer
const pick = useMentionPick({
  box: () => composerEl.value?.textarea,
  write: (text) => {
    inputText.value = text
    props.composer.onInputChanged()
  },
  files: named,
  attach: (file) => addReference(attachments, named.label(file.path)),
})
const queueExpanded = ref(false)
const editingId = ref(null)
watch(editingId, (now, before) => {
  if (before) props.chat.holdUnsent(before, false)
  if (now) props.chat.holdUnsent(now, true)
})
onBeforeUnmount(() => editingId.value && props.chat.holdUnsent(editingId.value, false))

const queue = computed(() => waitingRows(props.chat.queuedMessagesByTab[props.tabKey], props.chat.waitingByTab?.[props.tabKey]))
const visibleQueue = computed(() => (queueExpanded.value ? queue.value : queue.value.slice(0, QUEUE_VISIBLE)))

// A message that waits for its machine, or that a machine now away has queued, cannot be changed there.
const reachable = (qm) => !qm.waitsFor && !props.chat.machineAwayAt(props.tabKey)

const pending = computed(() => {
  const list = props.tabKey ? props.chat.messagesByTab?.[props.tabKey] || [] : []
  return list.filter(isOpenQuestion)
})
// Shown only while there is a draft that would not answer them; a phone shows them over the composer.
const pendingCount = computed(() => (inputText.value && !isCompact.value ? pending.value.length : 0))

// The draft box as an extension action sees it: it can read and fill the draft
// for the user, and nothing is sent until the user sends it.
function composerActionContext() {
  return {
    tab: props.tabKey,
    draft: inputText.value,
    setDraft: (text) => {
      inputText.value = String(text ?? "")
      props.composer.onInputChanged()
    },
    insertText: (text) => {
      inputText.value += String(text ?? "")
      props.composer.onInputChanged()
    },
  }
}

/** What a phone has behind the plus besides files. */
const more = computed(() => {
  const own = [{ id: "project", icon: "i-carbon-folder", name: it("touch.attach.project"), run: pickInProject }]
  if (!inputText.value.trim()) own.push({ id: "command", icon: "i-carbon-terminal", name: it("touch.attach.command"), run: startCommand })
  if (!guest.value) own.push({ id: "stickers", icon: "i-carbon-face-satisfied", name: it("stickers.title"), run: () => (choosing.value = true) })
  if (talk && (talkOffered.value || talk.on.value)) own.push({ id: "talk", icon: "i-carbon-headset", name: it(talk.on.value ? "talk.end" : "talk.short"), heardAs: it(talk.on.value ? "talk.end" : "talk.begin"), run: () => talk.toggle() })
  const actions = actionsFor("composer").map((action) => ({ id: `ext-${action.id}`, icon: action.icon, name: action.label, run: () => runAction(action, { target: "composer", ...composerActionContext() }) }))
  return [...own, ...actions]
})

function attachFiles(files, kind) {
  attaching.value = false
  composerEl.value?.addFiles(files, kind)
}

function pickInProject() {
  attaching.value = false
  emit("pick-file")
}

async function startCommand() {
  attaching.value = false
  inputText.value = "/"
  props.composer.onInputChanged()
  await nextTick()
  composerEl.value?.focus()
}

async function saveEdit(qm, parts) {
  const tab = props.tabKey
  editingId.value = null
  if ((await props.chat.editQueuedMessage(tab, qm.eventId, parts)) !== false) return
  props.composer.takeBack(tab, parts)
  ElMessage.warning(t("composer.editTooLate"))
}

async function cancelQueued(qm) {
  const tab = props.tabKey
  const taken = await props.chat.cancelQueuedMessage(tab, qm.eventId)
  if (taken === false) sayNotTakenBack(t)
  if (!taken) return
  const before = inputText.value
  props.composer.takeBack(tab, qm.rawContent ?? qm.content ?? "")
  if (props.tabKey !== tab || inputText.value === before) return
  nextTick(() => {
    const box = composerEl.value?.textarea
    box?.focus()
    const end = inputText.value.length
    box?.setSelectionRange(end, end)
  })
}

function onInput() {
  props.composer.onInputChanged()
  pick.look()
}

function onKeydown(e) {
  if (props.movePending || pick.onKey(e)) return
  const handled = handleSlashKeydown(e, {
    open: slash.open.value,
    entries: slash.entries.value,
    selectedIndex: slash.selectedIndex.value,
    move: slash.move,
    choose: props.composer.pick,
    dismiss: slash.dismiss,
  })
  if (handled) return
  if (e.key === "Escape" && room?.replying.value) {
    e.preventDefault()
    room.dropReply()
  }
}

const { send, stop: interrupt } = useStopBesideSend(isCompact, {
  send: () => props.composer.send(),
  stop: () => props.composer.interrupt(),
})
</script>

<style scoped src="@/features/chat/composer/composer-look.css"></style>
<style scoped>
.kt-tap .kt-chat-composer__toolbar[data-gone~="stickers"] > button.gives-way {
  display: none;
}
.kt-phone-card {
  border: 1px solid var(--v2-line-strong);
  border-radius: 1rem;
  background: var(--kt-color-warm-50, #f7f5f2);
}
html.dark .kt-phone-card {
  border-color: var(--kt-color-warm-700, #4a4540);
  background: var(--kt-color-warm-800, #3a3632);
}
.kt-phone-card:focus-within {
  border-color: var(--kg-edge-iolite);
}
.kt-phone-card :deep(.kt-chat-composer__shell) {
  border: 0;
  background: none;
}
/* A finger leaves no pointer on the button it pressed. */
@media (hover: none) {
  .kt-phone-card :deep(.kt-chat-composer__action--attach:hover:not(:active)) {
    color: var(--kc-idle);
    background: none;
  }
}
.kt-phone-card :deep(.kt-chat-composer__attachments) {
  flex-wrap: nowrap;
  margin: 0;
  padding: 0.5rem 0.5rem 0;
  overflow: auto hidden;
  scrollbar-width: none;
}
.kt-phone-card :deep(.kt-chat-composer__chip) {
  flex: none;
  padding-block: 0;
  max-width: 15rem;
}
.kt-phone-card :deep(.kt-given-notes) {
  margin: 0;
  padding: 0.25rem 0.75rem 0;
}
/* The toolbar says how much room the name of the model has; without enough it stands in the folder. */
.kt-phone-card :deep(.kt-chat-composer__toolbar) {
  container: kt-phone-tools / inline-size;
}
@container kt-phone-tools (max-width: 13.5rem) {
  .kt-phone-model {
    display: none;
  }
}
/* The text keeps the focus, and with it the keyboard, under what is being said. */
.kt-phone-card[data-speaks] :deep(textarea) {
  position: absolute;
  width: 1px;
  height: 1px;
  min-height: 0;
  opacity: 0;
  pointer-events: none;
}
.kt-in-card:not(:has(.kt-voice-preview)) {
  flex-wrap: nowrap;
}
.kt-in-card {
  margin: 0.25rem 0.25rem 0;
  border: 0;
  background: none;
}
.kt-in-card :deep([data-test="voice-goes-to"]) {
  display: none;
}
</style>
