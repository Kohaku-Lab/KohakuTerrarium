<template>
  <div v-for="answer in answers" :key="answer.id" class="flex items-center gap-2 px-3 py-1.5 kt-v2-b rounded-lg bg-amber/5 border border-amber/20 kt-text-body" data-test="answer-out">
    <span class="text-amber/60 shrink-0" :class="answer.ended ? 'i-carbon-warning-alt' : 'i-carbon-time'" />
    <span class="flex-1 min-w-0 truncate text-warm-600 dark:text-warm-400"
      ><b v-if="answer.said" class="font-medium text-warm-800 dark:text-warm-100">{{ answer.said }}</b
      >{{ answer.said && answer.about ? ` · ${answer.about}` : answer.about }}</span
    >
    <span v-if="answer.ended" class="text-coral-shadow dark:text-coral-light kt-text-caption shrink-0" :title="t('chat.answerEndedHint')" data-test="answer-ended">{{ t("chat.answerEnded") }}</span>
    <span v-else class="text-warm-500 kt-text-caption shrink-0" :title="answer.machine ? t('interaction.getsLater', { machine: answer.machine }) : t('chat.awaitsLinkHint')" data-test="answer-awaits">{{ answerAwaits(answer.machine, t) }}</span>
    <button type="button" class="i-carbon-close text-warm-400 hover:text-coral kt-text-body shrink-0" :title="t(answer.ended ? 'common.close' : 'question.takeBack')" :aria-label="`${t(answer.ended ? 'common.close' : 'question.takeBack')}: ${wordsOf(answer)}`" data-test="answer-out-back" @click="chat.takeAnswerBack(answer.id)" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, watch } from "vue"

import { answerAwaits, answerGiven } from "@/features/questions/answerGiven"
import { say } from "@/platform/announce/say"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The answers of the session of `chat` that their creatures do not have yet; each can be taken
 * back until it is sent. One whose question ended first stays, not sent, until the user closes it.
 * A screen reader is told of each new one.
 */
const props = defineProps({
  chat: { type: Object, required: true },
  // The conversation this stands in; the active one also has those of conversations not shown.
  tab: { type: String, default: "" },
})

const { t } = useI18n()
function isHere(tab) {
  if (!props.tab || tab === props.tab) return true
  return props.tab === props.chat.activeTab && !props.chat.visibleTabs.includes(tab)
}
const here = computed(() => Object.entries(props.chat.answersOut || {}).filter(([, answer]) => isHere(answer.tab)))
const answers = computed(() =>
  here.value.map(([id, { spec, about, ended, machine, ...resolution }]) => ({
    id,
    about,
    ended,
    machine,
    said: answerGiven(spec, resolution, t),
  })),
)
const wordsOf = ({ said, about }) => [said, about].filter(Boolean).join(" · ")

/** After how long it is known whether an answer waits, and for which machine, in ms. */
const KNOWN_MS = 600
const timers = new Set()
function tell(id) {
  const answer = answers.value.find((one) => one.id === id)
  if (answer && !answer.ended) say([wordsOf(answer), answerAwaits(answer.machine, t)].join(" · "))
}
watch(answers, (now, before) => {
  const had = new Set(before.map(({ id }) => id))
  for (const { id } of now) if (!had.has(id)) timers.add(setTimeout(tell, KNOWN_MS, id))
})
onBeforeUnmount(() => timers.forEach(clearTimeout))
</script>
