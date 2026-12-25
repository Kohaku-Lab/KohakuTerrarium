<template>
  <InboundMessages v-if="messages" :messages="messages" waiting :later="row.later" data-testid="waiting-event" />
  <div v-else class="flex items-center gap-2 px-3 py-1.5 kt-v2-b rounded-lg bg-amber/5 border border-amber/20 kt-text-body" data-testid="waiting-event">
    <span class="i-carbon-time text-amber/60 kt-text-body shrink-0" />
    <span class="text-warm-500 shrink-0 max-w-[45%] truncate">{{ title }}</span>
    <span class="text-warm-500 truncate flex-1">{{ row.kind === "job" ? "" : plainLine(row.preview) }}</span>
    <span class="text-warm-500 kt-text-caption shrink-0">{{ t(row.later ? "attention.laterOne" : "chat.queued") }}</span>
  </div>
</template>

<script setup>
import { computed } from "vue"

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
const title = computed(() => {
  const { kind, from, channel, preview } = props.row
  if (kind === "channel") return from ? `#${channel} · ${from}` : `#${channel}`
  if (kind === "job") return t("chat.waitingResult", { name: preview })
  if (goesOnKey(from)) return t(goesOnKey(from))
  if (kind === "drive") return t("chat.waitingDrive")
  return triggerName(t, from) || t("chat.waitingTrigger")
})
</script>
