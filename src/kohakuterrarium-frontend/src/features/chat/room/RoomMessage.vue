<template>
  <article class="room-row" :class="{ 'room-row--mine': mine, 'room-row--sticker': mine && isSticker(stickers, message), 'room-row--first': opens, 'room-row--touch': touch, 'room-row--flash': flashing, 'room-row--to-you': toYou, 'room-row--phone': phone, 'room-row--column': column }" :data-sender="mine ? 'you' : message.sender" v-bind="touch ? touchHandlers : {}" v-on="touch || !room ? {} : { contextmenu: onContextMenu }">
    <div v-if="moment" :class="phone ? 'room-day' : 'room-time'">{{ moment }}</div>
    <div v-if="fresh" class="room-fresh" data-test="room-new">{{ t("room.new") }}</div>
    <time v-if="phone && mine && opens" class="room-clock room-clock--mine">{{ clockOf(message, locale) }}</time>
    <div class="room-line">
      <RoomFace v-if="!mine && opens && !phone" class="room-side-face" :name="message.sender" />
      <div class="room-box" :style="pull ? { transform: `translateX(${pull}px)` } : null">
        <RoomQuote v-if="message.quote && column && !mine" v-bind="quoted" @jump="(id) => room.jumpTo(id, message)" />
        <div v-if="!mine && opens" class="room-name">
          <RoomFace v-if="phone" class="room-name-face" :name="message.sender" />
          <div class="room-who">
            <button v-if="room" type="button" class="room-name-button kt-tap-around truncate" :title="t('room.openChat', { name: message.sender })" data-test="room-sender" @click="room.openCreature(message.sender, message.senderId)">{{ message.sender }}</button>
            <span v-else class="truncate">{{ message.sender }}</span>
            <span v-if="message.model" class="room-model kt-text-micro truncate" :title="message.model" data-test="room-model"
              ><span aria-hidden="true">{{ bareModelName(message.model) }}</span
              ><span class="sr-only">{{ message.model }}</span></span
            >
          </div>
          <SiteChip v-if="site && namesSite" :node-id="site" />
          <time v-if="phone" class="room-clock">{{ clockOf(message, locale) }}</time>
        </div>
        <div v-if="decided" class="room-decided" data-test="room-decided"><span class="i-carbon-checkmark-outline" />{{ t("room.decided") }}</div>
        <RoomQuote v-if="message.quote && !(column && !mine)" v-bind="quoted" @jump="(id) => room.jumpTo(id, message)" />
        <div ref="bodyEl" class="room-body" :class="{ 'room-body--folded': fold.folded.value }" :style="fold.folded.value ? { maxHeight: `${fold.most.value}px` } : null"><RoomContent :message="message" /></div>
        <button v-if="fold.tall.value" type="button" class="room-more kt-tap-around" data-test="room-fold" @click="toggleFold">{{ fold.open.value ? t("room.showLess") : t("room.showAll", { n: fold.linesHidden.value }) }}</button>
        <div v-if="room && !touch" class="room-acts" data-test="room-actions">
          <time>{{ clockOf(message, locale) }}</time>
          <button type="button" data-test="room-reply" @click="room.replyTo(message)"><span class="i-carbon-reply" />{{ t("room.reply") }}</button>
          <button type="button" :title="t(decided ? 'room.undecide' : 'room.decide')" :aria-label="t(decided ? 'room.undecide' : 'room.decide')" :aria-pressed="decided" data-test="room-decide" @click="room.decide(message, !decided)"><span :class="decided ? 'i-carbon-checkmark-filled' : 'i-carbon-checkmark-outline'" /></button>
          <button type="button" :title="t('room.copy')" :aria-label="t('room.copy')" data-test="room-copy" @click="room.copy(message)"><span class="i-carbon-copy" /></button>
        </div>
      </div>
      <span v-if="pull" class="room-pull" :style="{ opacity: Math.min(1, -pull / 52) }" aria-hidden="true"><span class="i-carbon-reply" /></span>
    </div>
    <button v-if="touch" type="button" class="room-touch-acts" :aria-label="it('said.message')" aria-haspopup="dialog" data-test="room-message-more" @click="room.openMenu(message)"><span class="i-carbon-overflow-menu-horizontal" /></button>
    <div v-if="unheard" class="room-unheard" data-test="room-unheard">{{ t("room.unheard") }}</div>
    <div v-if="without.length" class="room-unheard" data-test="room-waits">{{ it("machine.messageWaits", { machines: listText(without, locale) }) }}</div>
    <RoomCall v-for="one in room?.callsOf(message) || []" :key="one.id" class="room-answered" :call="one" @open="room.openCreature(one.name, one.id)" />
    <div v-if="later.length" class="room-answered room-later" data-test="room-later">
      <button type="button" class="room-more kt-tap-around" :title="it('attention.readNowAll')" data-test="room-read-now" @click="room.readNow(later)">{{ it("attention.later") }}</button>
      <template v-for="(member, i) in later" :key="member.id"
        ><span v-if="i">{{ t("room.and") }}</span
        ><button type="button" class="room-more kt-tap-around" :title="it('attention.readNow', { name: member.name })" @click="room.readNow([member])">{{ member.name }}</button></template
      >
    </div>
    <div v-if="apart.length" class="room-answered" data-test="room-answered">
      {{ t("room.answered") }}
      <template v-for="(name, i) in apart" :key="name"
        ><span v-if="i">{{ t("room.and") }}</span
        ><button type="button" class="room-more kt-tap-around" :title="t('room.openAnswer', { name })" @click="room.openAnswer(name, id)">{{ name }}</button></template
      >
    </div>
    <div v-for="{ joined, names } in comings" :key="joined" class="room-coming" data-test="room-coming">{{ t(joined ? "room.nowIn" : "room.nowOut", { names: listText(names, locale) }) }}</div>
  </article>
</template>

<script setup>
import { computed, nextTick, ref } from "vue"

import SiteChip from "@/features/cluster/SiteChip.vue"
import { isSticker, useStickers } from "@/features/markdown/stickers"
import { mayHaveMarkup } from "@/features/chat/widgets/ktui/markup"
import RoomCall from "@/features/chat/room/RoomCall.vue"
import RoomContent from "@/features/chat/room/RoomContent.vue"
import RoomFace from "@/features/chat/room/RoomFace.vue"
import RoomQuote from "@/features/chat/room/RoomQuote.vue"
import { facePlace } from "@/features/chat/room/phone/faces"
import { useFold } from "@/features/chat/room/useFold"
import { useRowTouch } from "@/features/chat/room/useRowTouch"
import { useRoom } from "@/features/chat/room/room"
import { clockOf, dayWords, isMine, messageId, momentOf, opensRun, opensTime, speaksToYou, textOf } from "@/features/chat/room/rows"
import { useMentions } from "@/features/markdown/mentions"
import { bareModelName } from "@/features/models/inventory/modelName"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useDensity } from "@/platform/device/useDensity"
import { contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import { useI18n } from "@/platform/i18n/i18n"
import { listText } from "@/platform/i18n/listText"

/**
 * One message of a channel: the user's on the right in the colour of the chat,
 * a creature's across the column under its name, with its model beside it. The time stands over it after
 * a pause; what can be done with it comes on hover and right click. In the layout of a
 * phone or tablet the time is beside the name, the face where the user wants it (`phone/`), and a
 * message is held or pulled left, or has a button that shows once a key or a screen reader is on it.
 */
const props = defineProps({
  message: { type: Object, required: true },
  prevMessage: { type: Object, default: null },
  // The machine of the sender, "" while it does not matter.
  site: { type: String, default: "" },
})

const t = useV2T()
const { locale, t: it } = useI18n()
const room = useRoom()
const stickers = useStickers()
const touch = computed(() => !!room?.touch.value)
const { isCompact } = useDensity()
// A saved channel is read in the same layout, without the gestures.
const phone = computed(() => (room ? touch.value : isCompact.value))
const column = computed(() => phone.value && facePlace.value === "column")
const mine = computed(() => isMine(props.message))
const mentions = useMentions()
const toYou = computed(() => speaksToYou(props.message, mentions?.names() || []))
const id = computed(() => messageId(props.message))
const fresh = computed(() => !!room && room.firstUnread.value === id.value)
const moment = computed(() => {
  if (phone.value) return dayWords(props.message, props.prevMessage, locale.value)
  return opensTime(props.message, props.prevMessage) ? momentOf(props.message, locale.value) : ""
})
const comings = computed(() => room?.comings.value.get(id.value) || [])
const parted = computed(() => !!room?.comings.value.has(messageId(props.prevMessage)))
// A quote over the name needs the name under it.
const opens = computed(() => (column.value && !!props.message.quote) || fresh.value || parted.value || opensRun(props.message, props.prevMessage))
// Another machine is named with its creatures, the computer of the server once in the room.
const namesSite = computed(() => props.site !== "_host" || !room || room.firstFromServer.value === id.value)
const quoted = computed(() => ({ id: room ? props.message.replyTo : "", class: "mb-1.5", quote: props.message.quote, brief: phone.value }))
const decided = computed(() => (room ? room.isDecided(props.message) : !!props.message.decided))
const later = computed(() => room?.laterOf(props.message) || [])
const without = computed(() => room?.machinesWithout(props.message) || [])
const apart = computed(() => room?.answeredApart(props.message) || [])
const flashing = computed(() => !!room && room.flash.value === id.value)
const unheard = computed(() => !!room && room.unheard.value === id.value)

const bodyEl = ref(null)
const fold = useFold(bodyEl, { touch: () => phone.value, enabled: () => !mayHaveMarkup(textOf(props.message)) })
async function toggleFold(event) {
  const row = event.currentTarget.closest(".room-row")
  fold.open.value = !fold.open.value
  await nextTick()
  if (!fold.open.value) row?.scrollIntoView({ block: "nearest" })
}

const { pull, handlers: touchHandlers } = useRowTouch({
  enabled: () => touch.value,
  onHold: () => room.openMenu(props.message),
  onPull: () => room.replyTo(props.message),
})

function onContextMenu(event) {
  // Selected text, links and fields keep the browser's menu.
  if (event.target.closest("a[href], input, textarea, img") || String(window.getSelection() || "")) return
  event.preventDefault()
  room.openMenu(props.message, contextMenuAnchor(event))
}
</script>

<style scoped>
.room-touch-acts {
  position: absolute;
  right: 0;
  bottom: 0;
  z-index: 1;
  width: 2.75rem;
  height: 2.75rem;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: 0.75rem;
  background: var(--kg-card);
  color: var(--kg-text);
}
.room-touch-acts:not(:focus-visible) {
  opacity: 0;
  pointer-events: none;
}
.room-row {
  --room-gutter: 2.375rem;
  position: relative;
  min-width: 0;
  padding-top: 0.25rem;
}
.room-row--first {
  padding-top: 1.125rem;
}
/* Amber, because a creature speaks to the user: a straight line and its ground, square at every corner. */
.room-row--to-you {
  padding-bottom: 0.5rem;
}
.room-row--to-you:not(.room-row--first) {
  padding-top: 0.75rem;
}
.room-row--to-you .room-line::before {
  content: "";
  position: absolute;
  inset: -0.375rem -0.75rem;
  border-inline-start: 2px solid var(--kg-mark-amber);
  background: color-mix(in srgb, var(--kg-mark-amber) 6%, transparent);
  pointer-events: none;
}
.room-row--touch {
  touch-action: pan-y;
  user-select: none;
  -webkit-user-select: none;
  -webkit-touch-callout: none;
}
.room-row--touch :deep(:is(input, textarea)) {
  user-select: text;
  -webkit-user-select: text;
}
.room-time,
.room-fresh,
.room-coming {
  padding: 0.25rem 0 0.5rem;
  text-align: center;
  color: var(--kg-faint);
  font-size: var(--kt-fs-caption);
}
.room-coming {
  padding: 0.875rem 0 0;
  overflow-wrap: anywhere;
}
.room-coming + .room-coming {
  padding-top: 0.25rem;
}
.room-decided {
  display: flex;
  align-items: center;
  gap: 0.3125rem;
  margin-bottom: 0.125rem;
  color: var(--kg-ink-aquamarine);
  font-size: var(--kt-fs-caption);
  font-weight: 600;
}
.room-fresh {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  color: var(--kg-ink-iolite);
}
.room-fresh::before,
.room-fresh::after {
  content: "";
  flex: 1;
  height: 1px;
  background: var(--kg-edge-iolite);
}
.room-line {
  position: relative;
  display: flex;
  padding-inline-start: var(--room-gutter);
}
.room-side-face {
  position: absolute;
  inset-inline-start: 0;
  top: 0;
}
.room-box {
  position: relative;
  min-width: 0;
  max-width: 100%;
}
.room-row:not(.room-row--mine) .room-box {
  flex: 1 1 auto;
}
.room-row--mine .room-line {
  justify-content: flex-end;
}
.room-row--mine .room-box {
  max-width: min(78%, 36rem);
  padding: 0.4375rem 0.8125rem 0.5rem;
  border-radius: 0.75rem;
  background: color-mix(in srgb, var(--kg-text) 7%, transparent);
}
.room-row--sticker .room-box {
  padding: 0;
  background: none;
}
.room-name {
  display: flex;
  align-items: center;
  gap: 0.4375rem;
  min-width: 0;
  margin-bottom: 0.125rem;
  color: var(--kg-text-2);
  font-size: var(--kt-fs-body);
  font-weight: 600;
  line-height: 1.5;
}
/* One line: a model for which the name leaves too little room falls out of it. */
.room-who {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  column-gap: inherit;
  row-gap: 0.5rem;
  box-sizing: content-box;
  min-width: 0;
  height: 1.5em;
  /* Room for the ring of the focus. */
  margin: -0.1875rem;
  padding: 0.1875rem;
  overflow: hidden;
}
.room-who > * {
  max-width: 100%;
}
.room-who > .room-model {
  position: relative;
  flex: 1 1 4rem;
  min-width: 0;
  max-width: max-content;
  color: var(--kg-muted);
  font-weight: 400;
}
.room-name-button {
  min-width: 0;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.room-name-button:hover {
  text-decoration: underline;
}
.room-body {
  position: relative;
  color: var(--kt-conversation-text);
  font-size: var(--kt-fs-body);
  line-height: 1.6;
  overflow-wrap: anywhere;
}
/* The cut leaves the numbers of a list, which stand out to the left, whole. */
.room-body--folded {
  margin-inline-start: -0.75rem;
  padding-inline-start: 0.75rem;
  overflow: hidden;
  -webkit-mask-image: linear-gradient(to bottom, #000 calc(100% - 3.5rem), transparent);
  mask-image: linear-gradient(to bottom, #000 calc(100% - 3.5rem), transparent);
}
.room-more {
  min-height: 1.875rem;
  padding: 0;
  border: 0;
  background: none;
  color: var(--kg-ink-iolite);
  font: inherit;
  font-size: var(--kt-fs-body);
  cursor: pointer;
}
.room-more:hover {
  text-decoration: underline;
}
.room-acts {
  position: absolute;
  z-index: 3;
  top: -0.875rem;
  right: 0;
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 2px;
  border: 1px solid var(--kg-line-strong);
  border-radius: 0.5625rem;
  background: var(--v2-float, var(--kg-card));
  box-shadow: 0 2px 8px rgb(0 0 0 / 0.12);
  color: var(--kg-text-2);
  font-size: var(--kt-fs-caption);
  white-space: nowrap;
  opacity: 0;
  pointer-events: none;
}
.room-row--mine .room-acts {
  top: 0.1875rem;
  right: calc(100% + 0.375rem);
}
/* Beside a long message of a narrow room there is no place for them. */
@container (max-width: 45rem) {
  .room-row--mine .room-acts {
    top: auto;
    right: 0;
    bottom: calc(100% - 0.375rem);
  }
}
.room-row:hover .room-acts,
.room-acts:focus-within {
  opacity: 1;
  pointer-events: auto;
}
.room-acts time {
  padding: 0 0.5rem;
  color: var(--kg-muted);
  font-family: var(--font-mono);
}
.room-acts button {
  display: inline-flex;
  align-items: center;
  gap: 0.3125rem;
  height: 1.625rem;
  padding: 0 0.5rem;
  border: 0;
  border-radius: 0.375rem;
  background: none;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.room-acts button:hover {
  background: var(--kg-wash-iolite);
  color: var(--kg-ink-iolite);
}
.room-pull {
  position: absolute;
  right: 0.25rem;
  top: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
  margin-top: -1rem;
  border-radius: 50%;
  background: var(--kg-wash-iolite);
  color: var(--kg-ink-iolite);
}
.room-answered {
  padding: 0.25rem 0 0 var(--room-gutter);
  color: var(--kg-muted);
  font-size: var(--kt-fs-caption);
}
.room-row--mine .room-answered {
  text-align: end;
}
.room-answered .room-more {
  max-width: 100%;
  min-height: 0;
  overflow-wrap: anywhere;
  text-align: inherit;
  font-size: inherit;
}
.room-later .room-more {
  color: inherit;
}
.room-later .room-more:first-child {
  margin-inline-end: 0.25em;
}
.room-unheard {
  padding-top: 0.25rem;
  text-align: end;
  color: var(--kg-muted);
  font-size: var(--kt-fs-caption);
}
</style>

<style scoped src="./flash.css"></style>

<style scoped src="./phone/message.css"></style>
