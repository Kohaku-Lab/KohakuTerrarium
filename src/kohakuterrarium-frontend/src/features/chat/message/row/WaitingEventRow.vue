<template>
  <InboundMessages v-if="messages" :messages="messages" waiting :later="row.later" data-testid="waiting-event" />
  <div v-else class="kt-v2-b rounded-lg bg-amber/5 border border-amber/20 kt-text-body overflow-hidden" data-testid="waiting-event">
    <div :role="text ? 'button' : undefined" :tabindex="text ? 0 : undefined" :aria-expanded="text ? open : undefined" class="flex items-center gap-2 px-3 py-1.5" :class="text ? 'cursor-pointer select-none' : ''" @click="toggle" @keydown.enter="toggle" @keydown.space.prevent="toggle">
      <span class="i-carbon-time text-amber/60 kt-text-body shrink-0" />
      <span class="text-warm-500 shrink-0 max-w-[45%] truncate">{{ title }}</span>
      <span class="text-warm-500 truncate flex-1">{{ open ? "" : plainLine(text.slice(0, 2000)) }}</span>
      <span class="text-warm-500 kt-text-caption shrink-0">{{ t(row.later ? "attention.laterOne" : "chat.queued") }}</span>
      <span v-if="text" class="i-carbon-chevron-down kt-text-micro shrink-0 opacity-60 transition-transform" :class="{ 'rotate-180': open }" />
    </div>
    <ArrivedBox v-if="open && text" :all="() => ({ title, parts: () => [{ name: title, text, words: true }] })" class="text-warm-700 dark:text-warm-300 border-amber/20">
      <ArrivedText :text="text" />
    </ArrivedBox>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import ArrivedBox from "@/features/chat/message/arrived/ArrivedBox.vue"
import ArrivedText from "@/features/chat/message/arrived/ArrivedText.vue"
import InboundMessages from "./InboundMessages.vue"
import { waitingInboundOf } from "@/features/chat/store/inbound/inboundGroups"
import { goesOnKey } from "@/features/chat/store/inbound/inboundMessage"
import { triggerName } from "@/features/chat/store/inbound/triggerName"
import { useI18n } from "@/platform/i18n/i18n"
import { plainLine } from "@/state/message/plainText"

/** An event from elsewhere, or several messages, that the creature takes at its next round (see waitingEvents.js). */
const props = defineProps({ row: { type: Object, required: true } })
const { t } = useI18n()

const messages = computed(() => props.row.messages || (props.row.quote || props.row.later ? [waitingInboundOf(props.row)] : null))
/** What came; of finished work the row says all there is. */
const text = computed(() => (props.row.kind === "job" ? "" : props.row.preview || ""))
const open = ref(false)
function toggle() {
  if (text.value) open.value = !open.value
}
const title = computed(() => {
  const { kind, from, channel, preview } = props.row
  if (kind === "channel") return from ? `#${channel} · ${from}` : `#${channel}`
  if (kind === "job") return t("chat.waitingResult", { name: preview })
  if (goesOnKey(from)) return t(goesOnKey(from))
  if (kind === "drive") return t("chat.waitingDrive")
  return triggerName(t, from) || t("chat.waitingTrigger")
})
</script>
