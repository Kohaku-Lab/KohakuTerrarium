<template>
  <div v-for="(round, at) in rounds" :key="at" class="compare-cell min-w-0 px-4 pt-3 pb-5 flex flex-col gap-3" :class="{ 'is-last': at > 0 && at === rounds.length - 1 }" :style="{ gridRow: rowOf(at) + 1, gridColumn: column }" data-test="raise-compare-answer">
    <button v-if="steps[at].tools.length || steps[at].thought" type="button" class="kt-tap-around [@media(pointer:coarse)]:min-h-11 [@media(pointer:coarse)]:-mt-2 self-start max-w-full border-none bg-transparent p-0 flex items-center gap-1.5 kt-text-caption text-warm-500 hover:text-warm-700 dark:hover:text-warm-300" :aria-expanded="isOpen(at)" data-test="raise-compare-steps" @click="opened[at] = !opened[at]">
      <span class="i-carbon-chevron-right shrink-0 transition-transform" :class="{ 'rotate-90': isOpen(at) }" aria-hidden="true" />
      <span class="shrink-0">{{ t("raise.compare.steps") }}</span>
      <span class="min-w-0 truncate">{{ namesOf(steps[at]) }}</span>
    </button>
    <component :is="() => drawn(round, at)" />
    <div v-if="working && at === rounds.length - 1" class="kt-transcript-processing !p-0" :class="{ 'is-still': outage.line.value, 'is-quiet': !outage.line.value && silence.line.value }">
      <span :class="asks ? ASKS_SIGN : 'kt-transcript-processing__dot'" aria-hidden="true" />
      <span class="kt-transcript-processing__label"><SteadyText :text="workingLine" /></span>
      <span class="kt-transcript-processing__actions">
        <button v-for="action in actions" :key="action.label" type="button" class="kt-transcript-processing__action" @click="action.run()">{{ action.label }}</button>
      </span>
    </div>
  </div>
</template>

<script setup>
import { computed, h, reactive, watch } from "vue"

import "@/features/chat/message/row/chat-transcript-section.css"
import { ASKS_SIGN } from "@/design/signs"
import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { SteadyText } from "@/features/chat/message/row/SteadyText"
import { provideMessageEditDrafts } from "@/features/chat/message/row/messageEditDrafts"
import { contentToText } from "@/features/chat/message/useMessageRowActions"
import { summarizeBatch } from "@/features/chat/tools/chatToolGrouping"
import { provideDecisions } from "@/features/chat/tools/decisions"
import { holdsTurn } from "@/features/questions/open"
import { useOutage } from "@/features/session/chat/turn/useOutage"
import { useSilence } from "@/features/session/chat/turn/useSilence"
import { openModel } from "@/features/session/chat/slash/commandPages"
import { provideChanges } from "@/features/session/model/changes/provideChanges"
import { fileScope, provideConversationFiles } from "@/features/session/model/canvas/conversationFiles"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { provideSessionScreens } from "@/features/chat/tools/screen/sessionScreens"
import { rowOf } from "@/features/studio/raise/compare/grid"
import { roundsOf, stepsOf, withoutSteps } from "@/features/studio/raise/compare/rounds"
import { useI18n } from "@/platform/i18n/i18n"

/** One cell of answers for every question; how an answer came about is one line that opens. */
const props = defineProps({
  tabKey: { type: String, required: true },
  column: { type: Number, required: true },
})
/** `questions`: what the user said so far, as text. */
const emit = defineEmits(["questions"])

const { t } = useI18n()
const ctx = useSessionV2()
const { chat } = ctx
const messages = computed(() => chat.messagesByTab[props.tabKey] || [])
const { isDecision } = provideDecisions(() => messages.value)
provideMessageEditDrafts()
const writer = () => fileScope(ctx, props.tabKey).creature
provideConversationFiles(ctx, () => props.tabKey)
provideChanges(writer)
provideSessionScreens(ctx, writer)

const rounds = computed(() => roundsOf(messages.value))
const steps = computed(() => rounds.value.map((round) => stepsOf(round.rows)))
const opened = reactive({})
// A call that waits for the user is shown with its question.
const isOpen = (at) => opened[at] ?? rounds.value[at].rows.some(({ message }) => holdsTurn(message))

watch(
  () => rounds.value.map((round) => (round.question ? contentToText(round.question.content) : "")),
  (now, before) => String(now) !== String(before) && emit("questions", now),
  { immediate: true },
)

function namesOf({ tools }) {
  if (!tools.length) return t("chat.row.thinking")
  return summarizeBatch(tools)
    .names.map(([name, count]) => (count > 1 ? `${name} ×${count}` : name))
    .join(", ")
}

function drawn(round, at) {
  const rows = isOpen(at) ? round.rows : withoutSteps(round.rows)
  return rows.filter(({ message }) => !isDecision(message)).map(({ message, index }) => h(ChatMessage, { key: message.id ?? index, message, messageIdx: index, endsAnswer: false, tabId: props.tabKey }))
}

const working = computed(() => !!chat.processingByTab[props.tabKey])
const outage = useOutage(
  ctx.instance,
  () => props.tabKey,
  () => chat,
  (tab) => openModel(ctx, tab),
)
const silence = useSilence(
  () => props.tabKey,
  () => chat,
)
const asks = computed(() => !outage.line.value && !silence.line.value && messages.value.some(holdsTurn))
const workingLine = computed(() => outage.line.value || silence.line.value || t(asks.value ? "chat.processingAsk" : "chat.processingStreaming"))
const actions = computed(() => (outage.line.value ? outage.actions.value : [{ label: t("chat.stopGeneration"), run: () => chat.interrupt(props.tabKey) }]))
</script>

<style scoped>
/* So much room below the newest question that it can be scrolled to the top. */
.compare-cell.is-last {
  min-height: calc(100cqh - 2.5rem);
}
/* The cells are as wide as their column already. */
.compare-cell :deep(.kt-answer-width) {
  max-width: none;
}
</style>
