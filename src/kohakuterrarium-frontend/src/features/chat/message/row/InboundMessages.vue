<template>
  <div class="rounded-lg border overflow-hidden" :class="waiting ? 'kt-v2-b bg-amber/5 border-amber/20' : 'kt-answer-width max-w-[90%] bg-iolite/6 dark:bg-iolite/8 border-iolite/15 dark:border-iolite/20'" data-testid="inbound-messages">
    <RoomQuote v-if="answered" one-line class="mx-3 mt-1.5 !w-auto !pl-4.5" :quote="answered.quote" :id="target(answered)" @jump="goTo(answered)" />
    <div :role="opens ? 'button' : undefined" :tabindex="opens ? 0 : undefined" :aria-expanded="opens ? open : undefined" class="flex items-center gap-2 py-1.5 px-3" :class="[waiting ? 'kt-text-body text-warm-500' : 'kt-text-caption text-iolite-shadow dark:text-iolite-light', opens ? 'cursor-pointer select-none' : '']" @click="toggle" @keydown.enter="toggle" @keydown.space.prevent="toggle">
      <span class="kt-text-body shrink-0" :class="waiting ? 'i-carbon-time text-amber/60' : 'i-carbon-connect text-iolite dark:text-iolite-light'" />
      <span class="shrink-0 max-w-[70%] truncate" data-testid="inbound-heading">
        <template v-if="senders.length === 1">
          <span class="font-semibold">{{ senders[0].name }}</span>
          <span v-if="sent.length > 1"> · {{ t("chat.row.inboundCount", { count: sent.length }) }}</span>
          <span v-else-if="last.channel && last.from" :class="PLACE"> #{{ last.channel }}</span>
        </template>
        <template v-else>
          {{ t("chat.row.inboundCount", { count: sent.length }) }}
          <span v-for="sender in senders.slice(0, MAX_BANNER_GROUPS)" :key="sender.name" class="ml-1.5 opacity-80">{{ sender.name }} ×{{ sender.count }}</span>
          <span v-if="senders.length > MAX_BANNER_GROUPS" class="ml-1.5 opacity-80">+{{ senders.length - MAX_BANNER_GROUPS }}</span>
        </template>
      </span>
      <span v-if="sent.length > 1 && last.quote && !open" class="shrink-0 max-w-[30%] inline-flex items-center gap-1 opacity-80" data-testid="inbound-answers"
        ><span class="i-carbon-reply shrink-0" /><span class="truncate">{{ nameOf(last.quote) }}</span></span
      >
      <span v-if="last.ping" class="opacity-60 shrink-0">{{ t("chat.row.ping") }}</span>
      <span class="flex-1 min-w-0 truncate text-warm-600 dark:text-warm-400" data-testid="inbound-preview">{{ open ? "" : preview }}</span>
      <span v-if="sent.some((message) => message.crossNode)" class="shrink-0 inline-flex items-center gap-0.5 px-1 py-px rounded kt-text-micro bg-aquamarine/20 text-aquamarine-shadow dark:text-aquamarine-light" :title="t('cluster.graphEditor.crossSiteEdge')">
        <span class="i-carbon-network-3 w-2.5 h-2.5" />
        {{ t("cluster.chat.crossSiteBadge") }}
      </span>
      <button v-if="later && room" type="button" class="text-warm-500 kt-text-caption shrink-0 hover:underline kt-tap-around" :title="t('attention.readNowHere')" data-testid="inbound-read-now" @click.stop="room.readHere(sent.map((message) => message.channel))" @keydown.enter.stop @keydown.space.stop>{{ t("attention.laterOne") }}</button>
      <span v-else-if="waiting" class="text-warm-500 kt-text-caption shrink-0">{{ t(later ? "attention.laterOne" : "chat.queued") }}</span>
      <span v-if="opens" class="i-carbon-chevron-down kt-text-micro shrink-0 opacity-60 transition-transform" :class="{ 'rotate-180': open }" />
    </div>
    <div v-if="open" ref="listEl" class="px-3 py-2 border-t kt-text-body text-warm-700 dark:text-warm-300 max-h-96 overflow-y-auto flex flex-col gap-1" :class="waiting ? 'border-amber/20' : 'border-iolite/10 dark:border-iolite/15'" data-testid="inbound-list">
      <div v-for="message in sent" :key="message.id" class="flex items-baseline gap-2 min-w-0">
        <span v-if="senders.length > 1" class="shrink-0 max-w-[30%] truncate font-semibold text-iolite-shadow dark:text-iolite-light">{{ senderOf(message, t("chat.row.you")) }}</span>
        <span v-if="sent.length > 1" class="shrink-0 min-w-10 max-w-[30%] truncate" :class="message.channel ? PLACE : 'text-warm-500'">{{ message.channel ? `#${message.channel}` : t("chat.row.inboundDirect") }}</span>
        <span v-if="message.ping" class="opacity-60">{{ t("chat.row.ping") }}</span>
        <div v-else class="flex-1 min-w-0">
          <RoomQuote v-if="message.quote && !answered" one-line class="mb-0.5" :quote="message.quote" :id="target(message)" @jump="goTo(message)" />
          <component :is="scope || 'div'" v-bind="scope ? { sender: message.from } : {}">
            <MarkdownRenderer :content="readableNote(message.text, t)" :origin="origin" />
          </component>
        </div>
      </div>
    </div>
    <WholeButton v-if="open && overflows" class="px-3 w-full border-t" :class="waiting ? 'border-amber/20' : 'border-iolite/10 dark:border-iolite/15'" @open="showWhole" />
  </div>
</template>

<script setup>
import { computed, inject, ref } from "vue"

import RoomQuote from "@/features/chat/room/RoomQuote.vue"
import { useRoom } from "@/features/chat/room/room"
import { lineOf } from "@/features/chat/room/rows"
import { useWhole } from "@/features/chat/whole/useWhole"
import WholeButton from "@/features/chat/whole/WholeButton.vue"
import { useOverflows } from "@/design/dom/useOverflows"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { CREATURE_NAMES_KEY, SENDER_SCOPE_KEY } from "./senderScope.js"
import { MAX_BANNER_GROUPS } from "@/features/chat/message/backgroundResult"
import { useI18n } from "@/platform/i18n/i18n"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { senderOf, sendersOf } from "@/features/chat/store/inbound/inboundGroups"
import { readableNote } from "@/features/chat/store/inbound/senderNote"

/** One bar for what other creatures sent, which opens to every message in its order. */
const props = defineProps({
  // `{id, from, channel, text, crossNode, ping, replyTo, quote}` each (see features/chat/store/inbound/inboundGroups.js)
  messages: { type: Array, required: true },
  waiting: { type: Boolean, default: false },
  // They wait for a later turn than the next one.
  later: { type: Boolean, default: false },
  origin: { type: String, default: null },
})
const { t } = useI18n()
const inRoom = useV2T()
const scope = inject(SENDER_SCOPE_KEY, null)
const names = inject(CREATURE_NAMES_KEY, null)
/** The messages, each from the name of who sent it. */
const sent = computed(() => props.messages.map((message) => (names?.value.has(message.from) ? { ...message, from: names.value.get(message.from) } : message)))

const room = useRoom()

const PLACE = "text-aquamarine-shadow dark:text-aquamarine-light"

const open = ref(false)
const last = computed(() => sent.value[sent.value.length - 1])
const senders = computed(() => sendersOf(sent.value, t("chat.row.you")))
const opens = computed(() => sent.value.length > 1 || !!last.value.text)
const preview = computed(() => lineOf(readableNote(last.value.text, t).slice(0, 2000), inRoom).slice(0, 300))

/** One message that answers another says so above itself. */
const answered = computed(() => (sent.value.length === 1 && last.value.quote ? last.value : null))
const nameOf = (quote) => senderOf({ from: quote.sender, channel: last.value.channel }, t("chat.row.you"))
const target = (message) => (room ? message.replyTo : "")
const goTo = (message) => room.openMessage(message.channel, message.replyTo)

const listEl = ref(null)
const overflows = useOverflows(listEl)
const openWindow = useWhole()
const sayer = (message) => [senderOf(message, t("chat.row.you")), message.channel && message.from ? `#${message.channel}` : ""].filter(Boolean).join(" · ")
const showWhole = () =>
  openWindow({
    title: sent.value.length > 1 ? t("chat.row.inboundCount", { count: sent.value.length }) : sayer(last.value),
    parts: () => sent.value.filter((message) => message.text).map((message) => ({ key: message.id, name: sayer(message), text: readableNote(message.text, t), words: true })),
  })

function toggle() {
  if (opens.value) open.value = !open.value
}
</script>
