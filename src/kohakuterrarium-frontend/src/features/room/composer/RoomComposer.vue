<template>
  <div class="room-composer kt-tap relative" data-bottom-bar data-control="session.say" :class="{ 'room-composer--touch': touch }" @keyup="pick.look" @click="pick.look">
    <MentionList v-if="pick.open.value" :options="pick.options.value" :word="pick.word.value" :selected="pick.selected.value" @choose="pick.choose" @select="pick.selected.value = $event" />
    <p v-if="movePending" class="mb-1.5 kt-text-caption text-amber-shadow dark:text-amber-light" role="status">{{ it(PROJECT_MOVE_HINT) }}</p>
    <p v-if="waiters.length && !touch" class="mb-1.5 flex flex-wrap items-center gap-x-2 kt-text-caption text-amber-shadow dark:text-amber-light" role="status" data-test="room-waiting">
      <span class="shrink-0" :class="ASKS_SIGN" />{{ t("room.waiting") }}
      <button v-for="name in waiters" :key="name" type="button" class="border-0 bg-transparent p-0 font-medium text-inherit underline decoration-dotted underline-offset-3 hover:decoration-solid" :title="t('room.openChat', { name })" @click="room.openCreature(name)">{{ name }}</button>
    </p>
    <div class="room-composer__box">
      <div v-if="room.replying.value" class="room-composer__reply" data-test="room-replying">
        <RoomQuote :id="messageId(room.replying.value)" class="flex-1" :quote="quoteOf(room.replying.value)" @jump="(id) => room.jumpTo(id)" />
        <button type="button" class="room-composer__drop" :title="t('room.dropReply')" :aria-label="t('room.dropReply')" data-test="room-drop-reply" @mousedown.prevent @click="room.dropReply"><span class="i-carbon-close" /></button>
      </div>
      <ChatComposer :ref="setComposerEl" v-model="inputText" v-model:attachments="attachments" host-attach :disabled="movePending" allow-interrupt-when-disabled :processing="room.teamWorks.value" :compact-mode="isCompact" :touch="touch" :show-context-actions="false" managed-submit :placeholder="placeholder" :labels="{ ...composer.labels.value, message: placeholder, stop: t('room.stopTeam') }" aria-autocomplete="list" :aria-expanded="pick.open.value" input-role="combobox" :attachment-transform="composer.transformAttachment" :pasted-files-text="pastedPaths" :paste-context="tabKey || ''" @attach="attach" @submit="send" @interrupt="stop" @error="composer.onAttachmentError" @input="onInput" @keydown="onKeydown" @blur="pick.close">
        <template #after-input>
          <StickerButton v-model:open="choosing" :disabled="movePending" />
          <button type="button" class="room-composer__at" :title="t('room.pickName')" :aria-label="t('room.pickName')" :disabled="movePending" data-test="room-at" @mousedown.prevent @click.stop="pick.begin">@</button>
        </template>
        <template #attachment-icon="{ attachment }"><AttachmentMark :attachment="attachment" /></template>
        <template #attachment-name="{ attachment }"><PointedName :attachment="attachment" :tab="tabKey || ''" /></template>
        <template #attachments-note><GivenNotes :attachments="attachments" :chat="chat" :tab="tabKey || ''" /></template>
        <template #remove-icon><span class="i-carbon-close" /></template>
        <template #more-icon><span class="i-carbon-add" /></template>
        <template #stop-icon><span class="i-carbon-stop-filled" /></template>
        <template #send-icon><span class="i-carbon-send points-right" /></template>
      </ChatComposer>
    </div>
    <input ref="filesEl" type="file" multiple class="hidden" data-test="room-files" @change="onFiles" />
    <StickerPicker v-if="choosing" @send="(text) => composer.sendBeside(text, [])" @close="choosing = false" />
    <AttachSheet v-if="attaching" project @close="attaching = false" @files="attachFiles" @project="pickInProject" />
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, ref } from "vue"

import { ASKS_SIGN } from "@/design/signs"
import PointedName from "@/features/canvas/pointing/PointedName.vue"
import { addReference } from "@/features/canvas/pointing/fileReference"
import AttachmentMark from "@/features/session/chat/AttachmentMark.vue"
import MentionList from "@/features/session/chat/mention/MentionList.vue"
import { useMentionPick } from "@/features/session/chat/mention/useMentionPick"
import RoomQuote from "@/features/room/message/RoomQuote.vue"
import { mentionable } from "@/features/room/model/mentions"
import { useRoom } from "@/features/room/model/room"
import { messageId, quoteOf } from "@/features/room/model/rows"
import { useV2T } from "@/features/session/model/v2Strings"
import StickerButton from "@/features/stickers/StickerButton.vue"
import AttachSheet from "@/features/session/touch/pick/AttachSheet.vue"
import { PROJECT_MOVE_HINT } from "@/features/shell/store/projectMove"
import { pastedPaths } from "@/platform/desktop/useDesktopFileDrop"
import { waitersOf } from "@/features/shell/waiting/asks"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import ChatComposer from "@/features/chat/composer/ChatComposer.vue"
import GivenNotes from "@/features/chat/composer/GivenNotes.vue"
import { shouldSendOnEnter } from "@/features/chat/composer/chatInput"
import { useStopBesideSend } from "@/features/chat/composer/useStopBesideSend"

/**
 * The composer of a channel, one line high until the text needs more: files,
 * the text, an `@` that lists the members and files, send, and stop for the
 * members while they work. The message being answered lies on top of the text. What concerns one creature only (its
 * model, its context, commands) is not here. Who of the room waits for the user
 * is named over it, where no dock asks. Emits `pick-file` to choose a
 * file of the project to point at.
 */
const props = defineProps({
  composer: { type: Object, required: true },
  tabKey: { type: String, default: null },
  movePending: { type: Boolean, default: false },
})
const emit = defineEmits(["pick-file"])

const StickerPicker = defineAsyncComponent(() => import("@/features/stickers/StickerPicker.vue"))
const t = useV2T()
const { t: it } = useI18n()
const room = useRoom()
const { isCompact, byFinger } = useDensity()
const touch = room.touch
const waiters = computed(() => waitersOf(room.asks.value))
const { inputText, attachments, composerEl } = props.composer
const setComposerEl = (el) => (composerEl.value = el)
const box = () => composerEl.value?.textarea
const placeholder = computed(() => t(touch.value ? "room.writeShort" : "room.write", { channel: room.channel.value }))

function write(text) {
  inputText.value = text
  props.composer.onInputChanged()
}
const { named } = props.composer
const pick = useMentionPick({
  box,
  write,
  members: (word) => mentionable(room.members.value, room.rows.value, word),
  files: named,
  attach: (file) => addReference(attachments, named.label(file.path)),
})
const handle = { focus: () => box()?.focus({ preventScroll: true }), insertName: pick.insert }
room.useComposer(handle)
onBeforeUnmount(() => room.useComposer(null))

function onInput() {
  props.composer.onInputChanged()
  pick.look()
}

function onKeydown(event) {
  if (props.movePending || pick.onKey(event)) return
  if (event.key === "Escape" && room.replying.value) {
    event.preventDefault()
    room.dropReply()
    return
  }
  if (shouldSendOnEnter(event, { isTouch: byFinger.value })) {
    event.preventDefault()
    send()
  }
}

const { send, stop } = useStopBesideSend(isCompact, {
  send: () => props.composer.send(),
  stop: room.stopTeam,
})

const filesEl = ref(null)
const attaching = ref(false)
const choosing = ref(false)
function attach() {
  if (touch.value) attaching.value = true
  else filesEl.value?.click()
}
function attachFiles(files, kind) {
  attaching.value = false
  composerEl.value?.addFiles(files, kind)
}
function onFiles(event) {
  const files = [...event.target.files]
  event.target.value = ""
  if (files.length) attachFiles(files)
}
function pickInProject() {
  attaching.value = false
  emit("pick-file")
}
</script>

<style scoped>
.room-composer__box {
  border: 1px solid var(--v2-line-strong);
  border-radius: 0.75rem;
  background: var(--kg-card);
}
.room-composer__box:focus-within {
  border-color: var(--kg-mark-iolite);
}
.room-composer__reply {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.375rem 0.375rem 0 0.625rem;
}
.room-composer__drop {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 2rem;
  height: 2rem;
  border: 0;
  border-radius: 0.5rem;
  background: none;
  color: var(--kg-muted);
  cursor: pointer;
}
.room-composer :deep(.kt-chat-composer__attachments) {
  margin: 0;
  padding: 0.5rem 0.5rem 0;
}
.room-composer :deep(.kt-chat-composer__chip) {
  padding: 0.25rem 0.625rem;
  border-color: var(--kg-line-strong);
  font-size: var(--kt-fs-caption);
}
.room-composer :deep(.kt-chat-composer__shell) {
  align-items: flex-end;
  gap: 0.125rem;
  padding: 0.25rem;
  border: 0;
}
.room-composer :deep(.kt-chat-composer__shell textarea) {
  min-height: 2.125rem;
  padding: 0.375rem;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--kg-text);
  font-size: var(--kt-fs-body);
  line-height: 1.375rem;
}
.room-composer :deep(.kt-chat-composer__shell textarea::placeholder) {
  color: var(--kg-faint);
  opacity: 1;
}
.room-composer :deep(.kt-chat-composer__shell > button) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 2.125rem;
  height: 2.125rem;
  min-width: 0;
  min-height: 0;
  padding: 0;
  border-radius: 0.5rem;
  color: var(--kg-muted);
  font: inherit;
  font-size: var(--kt-fs-emphasis);
}
.room-composer :deep(.kt-chat-composer__shell > button:hover:not(:disabled)) {
  background: var(--kg-wash-iolite);
  color: var(--kg-ink-iolite);
}
.room-composer :deep(.kt-chat-composer__shell > .kt-chat-composer__primary:not(:disabled)) {
  background-color: var(--kg-solid-iolite);
  color: #fff;
}
.room-composer :deep(.kt-chat-composer__shell > .kt-chat-composer__primary:hover:not(:disabled)) {
  background-color: var(--kg-solid-iolite-hover);
  color: #fff;
}
.room-composer :deep(.kt-chat-composer__shell > .kt-chat-composer__primary.is-stop) {
  background-color: color-mix(in srgb, var(--kt-color-coral, #d46b6b) 90%, transparent);
}
.room-composer :deep(.kt-chat-composer__shell > .kt-chat-composer__primary.is-stop:hover) {
  background-color: var(--kt-color-coral, #d46b6b);
}
.room-composer--touch :deep(.kt-chat-composer__shell) {
  padding: 0;
}
.room-composer--touch :deep(.kt-chat-composer__shell textarea) {
  min-height: 2.75rem;
  padding: 0.625rem 0.125rem;
  line-height: 1.5rem;
}
.room-composer--touch :deep(.kt-chat-composer__shell > button) {
  width: 2.625rem;
  height: 2.75rem;
  font-size: 1.125rem;
}
/* The coloured part is smaller than what a finger hits. */
.room-composer--touch :deep(.kt-chat-composer__shell > .kt-chat-composer__primary) {
  border: 0.25rem solid transparent;
  border-radius: 0.75rem;
  background-clip: padding-box;
}
</style>
