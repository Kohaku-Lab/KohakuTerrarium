<template>
  <InboundMessages v-if="row.messages" :messages="row.messages" waiting data-testid="waiting-event" />
  <div v-else class="flex items-center gap-2 px-3 py-1.5 kt-v2-b rounded-lg bg-amber/5 border border-amber/20 text-sm" data-testid="waiting-event">
    <span class="i-carbon-time text-amber/60 text-xs shrink-0" />
    <span class="text-warm-500 dark:text-warm-400 shrink-0 max-w-[45%] truncate">{{ title }}</span>
    <span class="text-warm-500 dark:text-warm-400 truncate flex-1">{{ row.kind === "job" ? "" : row.preview }}</span>
    <span class="text-warm-300 dark:text-warm-600 text-xs shrink-0">{{ t("chat.queued") }}</span>
  </div>
</template>

<script setup>
import { computed } from "vue"

import InboundMessages from "./InboundMessages.vue"
import { RESTARTED } from "@/features/chat/store/inbound/inboundMessage"
import { useI18n } from "@/platform/i18n/i18n"

/** An event from elsewhere, or several messages, that the creature takes at its next round (see waitingEvents.js). */
const props = defineProps({ row: { type: Object, required: true } })
const { t } = useI18n()

const title = computed(() => {
  const { kind, from, channel, preview } = props.row
  if (kind === "channel") return from ? `#${channel} · ${from}` : `#${channel}`
  if (kind === "job") return t("chat.waitingResult", { name: preview })
  if (from === RESTARTED) return t("chat.row.serverRestarted")
  if (kind === "drive") return t("chat.waitingDrive")
  return from || t("chat.waitingTrigger")
})
</script>
