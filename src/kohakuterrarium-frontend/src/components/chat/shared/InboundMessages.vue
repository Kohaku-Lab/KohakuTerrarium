<template>
  <div class="rounded-lg border overflow-hidden" :class="waiting ? 'kt-v2-b bg-warm-100/60 dark:bg-warm-800/40 border-warm-200 dark:border-warm-700' : 'max-w-[90%] bg-iolite/6 dark:bg-iolite/8 border-iolite/15 dark:border-iolite/20'" data-testid="inbound-messages">
    <div :role="opens ? 'button' : undefined" :tabindex="opens ? 0 : undefined" :aria-expanded="opens ? open : undefined" class="flex items-center gap-2 py-1.5 px-3" :class="[waiting ? 'text-sm text-warm-600 dark:text-warm-300' : 'text-xs text-iolite-shadow dark:text-iolite-light', opens ? 'cursor-pointer select-none' : '']" @click="toggle" @keydown.enter="toggle" @keydown.space.prevent="toggle">
      <span class="i-carbon-connect text-xs shrink-0" :class="waiting ? 'text-warm-400' : 'text-iolite dark:text-iolite-light'" />
      <span class="shrink-0 max-w-[70%] truncate" data-testid="inbound-heading">
        <template v-if="senders.length === 1">
          <span class="font-semibold">{{ senders[0].name }}</span>
          <span v-if="messages.length > 1"> · {{ t("chat.row.inboundCount", { count: messages.length }) }}</span>
          <span v-else-if="last.channel && last.from" :class="PLACE"> #{{ last.channel }}</span>
        </template>
        <template v-else>
          {{ t("chat.row.inboundCount", { count: messages.length }) }}
          <span v-for="sender in senders.slice(0, MAX_BANNER_GROUPS)" :key="sender.name" class="ml-1.5 opacity-80">{{ sender.name }} ×{{ sender.count }}</span>
          <span v-if="senders.length > MAX_BANNER_GROUPS" class="ml-1.5 opacity-80">+{{ senders.length - MAX_BANNER_GROUPS }}</span>
        </template>
      </span>
      <span v-if="last.ping" class="opacity-60 shrink-0">{{ t("chat.row.ping") }}</span>
      <span class="flex-1 min-w-0 truncate text-warm-600 dark:text-warm-400" data-testid="inbound-preview">{{ open ? "" : preview }}</span>
      <span v-if="messages.some((message) => message.crossNode)" class="shrink-0 inline-flex items-center gap-0.5 px-1 py-px rounded text-[9px] uppercase tracking-wider bg-aquamarine/20 text-aquamarine-shadow dark:text-aquamarine-light" :title="t('cluster.graphEditor.crossSiteEdge')">
        <span class="i-carbon-network-3 w-2.5 h-2.5" />
        {{ t("cluster.chat.crossSiteBadge") }}
      </span>
      <span v-if="waiting" class="text-warm-400 dark:text-warm-500 text-xs shrink-0">{{ t("chat.waiting") }}</span>
      <span v-if="opens" class="i-carbon-chevron-down text-[10px] shrink-0 opacity-60 transition-transform" :class="{ 'rotate-180': open }" />
    </div>
    <div v-if="open" class="px-3 py-2 border-t text-xs text-warm-700 dark:text-warm-300 max-h-96 overflow-y-auto flex flex-col gap-1" :class="waiting ? 'border-warm-200 dark:border-warm-700' : 'border-iolite/10 dark:border-iolite/15'" data-testid="inbound-list">
      <div v-for="message in messages" :key="message.id" class="flex items-baseline gap-2 min-w-0">
        <span v-if="senders.length > 1" class="shrink-0 max-w-[30%] truncate font-semibold text-iolite-shadow dark:text-iolite-light">{{ senderOf(message) }}</span>
        <span v-if="messages.length > 1" class="shrink-0 min-w-10 max-w-[30%] truncate" :class="message.channel ? PLACE : 'text-warm-500 dark:text-warm-400'">{{ message.channel ? `#${message.channel}` : t("chat.row.inboundDirect") }}</span>
        <span v-if="message.ping" class="opacity-60">{{ t("chat.row.ping") }}</span>
        <component :is="scope || 'div'" v-else v-bind="scope ? { sender: message.from } : { class: 'flex-1 min-w-0' }">
          <MarkdownRenderer class="flex-1 min-w-0" :content="message.text" :origin="origin" />
        </component>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, inject, ref } from "vue"

import MarkdownRenderer from "../../../public/chat/MarkdownRenderer.vue"
import { SENDER_SCOPE_KEY } from "./senderScope.js"
import { MAX_BANNER_GROUPS } from "@/utils/backgroundResult"
import { useI18n } from "@/utils/i18n"
import { senderOf, sendersOf } from "@/utils/inboundGroups"

/** One bar for what other creatures sent, which opens to every message in its order. */
const props = defineProps({
  // `{id, from, channel, text, crossNode, ping}` each (see utils/inboundGroups.js)
  messages: { type: Array, required: true },
  waiting: { type: Boolean, default: false },
  origin: { type: String, default: null },
})
const { t } = useI18n()
const scope = inject(SENDER_SCOPE_KEY, null)

const PLACE = "text-aquamarine-shadow dark:text-aquamarine-light"

const open = ref(false)
const last = computed(() => props.messages[props.messages.length - 1])
const senders = computed(() => sendersOf(props.messages))
const opens = computed(() => props.messages.length > 1 || !!last.value.text)
const preview = computed(() => last.value.text.trim().split("\n", 1)[0].slice(0, 300))

function toggle() {
  if (opens.value) open.value = !open.value
}
</script>
