<template>
  <div v-for="answer in answers" :key="answer.id" class="flex items-center gap-2 px-3 py-1.5 kt-v2-b rounded-lg bg-amber/5 border border-amber/20 kt-text-body" data-test="answer-out">
    <span class="text-amber/60 shrink-0" :class="answer.ended ? 'i-carbon-warning-alt' : 'i-carbon-time'" />
    <span class="flex-1 min-w-0 truncate text-warm-600 dark:text-warm-400"
      ><b v-if="answer.said" class="font-medium text-warm-800 dark:text-warm-100">{{ answer.said }}</b
      >{{ answer.said && answer.about ? ` · ${answer.about}` : answer.about }}</span
    >
    <span v-if="answer.ended" class="text-coral-shadow dark:text-coral-light kt-text-caption shrink-0" :title="t('chat.answerEndedHint')" data-test="answer-ended">{{ t("chat.answerEnded") }}</span>
    <span v-else class="text-warm-500 kt-text-caption shrink-0" :title="t('chat.awaitsLinkHint')">{{ t("chat.awaitsLink") }}</span>
    <button type="button" class="i-carbon-close text-warm-400 hover:text-coral kt-text-body shrink-0" :title="t(answer.ended ? 'common.close' : 'question.takeBack')" :aria-label="t(answer.ended ? 'common.close' : 'question.takeBack')" data-test="answer-out-back" @click="chat.takeAnswerBack(answer.id)" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import { answerLine } from "@/features/chat/widgets/legacy/legacyShared"
import { endOf, isAsked } from "@/features/questions/model"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The answers of the session of `chat` that KT does not have yet; each can be taken back until
 * it is sent. One whose question ended first stays, not sent, until the user closes it.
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
  here.value.map(([id, { spec, about, ended, ...resolution }]) => ({
    id,
    about,
    ended,
    said: isAsked({ payload: spec }) ? endOf(spec, resolution, t) : answerLine({ spec, resolution }, t),
  })),
)
</script>
