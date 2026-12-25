<template>
  <div class="kt-tap shrink-0" :class="shown ? 'px-4 pt-1.5 pb-2' : ''" data-test="approval-dock">
    <template v-if="shown">
      <PromptCard v-if="shown.as === 'card'" :key="ask.key" class="kt-ask-card" collapsible :item="ask" @answer="(id, values) => waiting.answer(ask, id, values)" @read="read(ask)" @collapse="putAway(ask)" />
      <button v-else type="button" class="kt-ask-line kt-v2-b w-full min-h-[46px] px-3 rounded-xl border border-amber/50 flex items-center gap-2 text-left text-sm text-warm-800 dark:text-warm-100" data-test="approval-line" @mousedown.prevent @click="open(ask)">
        <span class="shrink-0" :class="ASKS_SIGN" />
        <span class="truncate" :class="deed ? 'flex-1 min-w-0' : 'shrink-0 max-w-[70%]'"><PromptTitle :item="ask" /></span>
        <span v-if="!deed" class="flex-1 min-w-0 truncate text-warm-600 dark:text-warm-400" :class="approvalOf(ask.message) ? 'font-mono text-[12.5px]' : ''">{{ promptSummary(ask.message) }}</span>
        <span class="shrink-0 text-warm-400" :class="ask.message && !tight ? 'i-carbon-chevron-up' : 'i-carbon-chevron-right'" />
      </button>
    </template>
    <PromptSheet v-if="reading" :key="reading.key" :item="reading" @close="readingKey = ''" @answer="(id, values) => waiting.answer(reading, id, values) && (readingKey = '')" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { ASKS_SIGN } from "@/design/signs"
import { isAsked } from "@/features/questions/model"
import { creatureNameFor, tabKeyFor } from "@/features/session/model/creatureKeys"
import { isWholeInChat } from "@/features/session/model/questions"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { dockAsk } from "@/features/shell/waiting/asks"
import PromptCard from "@/features/shell/waiting/PromptCard.vue"
import PromptSheet from "@/features/shell/waiting/PromptSheet.vue"
import PromptTitle from "@/features/shell/waiting/PromptTitle.vue"
import { approvalOf, askOf, promptSummary, wholeDeedOf } from "@/features/shell/waiting/approval"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One question of this session, between the chat and the strip: an approval of
 * the open conversation to answer in place, else a line that opens it. `asks`
 * are the session's questions, `tight` allows only the line, `atEnd` says that
 * the end of the chat is on the screen. `v-model:asking` holds the key of the
 * question it shows; `find` asks to scroll to a message.
 */
const props = defineProps({
  asks: { type: Array, required: true },
  tight: { type: Boolean, default: false },
  atEnd: { type: Boolean, default: true },
  asking: { type: String, default: "" },
})
const emit = defineEmits(["update:asking", "find"])

const ctx = useSessionV2()
const chat = ctx.chat
const waiting = useWaiting()
const { t } = useI18n()
const opened = ref("")
const closed = ref([])
const readingKey = ref("")

const who = computed(() => creatureNameFor(chat.activeTab, chat._rootSourceName))
const shown = computed(() => dockAsk(props.asks, { who: who.value, opened: opened.value, closed: closed.value, tight: props.tight, onScreen: props.atEnd }))
const ask = computed(() => shown.value?.ask || null)
const reading = computed(() => props.asks.find((a) => a.key === readingKey.value) || null)
// A title that says all of it stands alone.
const deed = computed(() => !!ask.value && wholeDeedOf(askOf(ask.value) || {}, t))

watch(
  () => ask.value?.key || "",
  (key) => emit("update:asking", key),
  { immediate: true },
)
watch(who, () => (opened.value = ""))

function read(item) {
  document.activeElement?.blur?.()
  readingKey.value = item.key
}

function putAway(item) {
  opened.value = ""
  closed.value = [...closed.value, item.key]
}

function open(item) {
  if (approvalOf(item.message)) {
    if (props.tight) return read(item)
    closed.value = closed.value.filter((key) => key !== item.key)
    opened.value = item.key
  } else if (isAsked(item.message) && !(item.who === who.value && isWholeInChat(item.message))) ctx.openSide("question", { id: item.key })
  else if (item.message && item.who === who.value) emit("find", item.message.id)
  else chat.openTab(item.tab || tabKeyFor(item.who, chat._rootSourceName))
}
</script>

<style scoped>
.kt-ask-line {
  background: color-mix(in srgb, #d4920a 8%, var(--v2-float));
}
.kt-ask-card {
  max-height: 56vh;
}
</style>
