<template>
  <div v-for="answer in answers" :key="answer.id" class="flex items-center gap-2 px-3 py-1.5 kt-v2-b rounded-lg bg-amber/5 border border-amber/20 kt-text-body" data-test="answer-out">
    <span class="i-carbon-time text-amber/60 shrink-0" />
    <span class="flex-1 min-w-0 truncate text-warm-600 dark:text-warm-400"
      ><b v-if="answer.said" class="font-medium text-warm-800 dark:text-warm-100">{{ answer.said }}</b
      >{{ answer.said && answer.about ? ` · ${answer.about}` : answer.about }}</span
    >
    <span class="text-warm-500 kt-text-caption shrink-0" :title="t('chat.awaitsLinkHint')">{{ t("chat.awaitsLink") }}</span>
    <button type="button" class="i-carbon-close text-warm-400 hover:text-coral kt-text-body shrink-0" :title="t('machine.takeBack')" :aria-label="t('machine.takeBack')" data-test="answer-out-back" @click="chat.takeAnswerBack(answer.id)" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import { answerLine } from "@/features/chat/widgets/legacy/legacyShared"
import { endOf, isAsked } from "@/features/questions/model"
import { promptSummary } from "@/features/shell/waiting/approval"
import { useI18n } from "@/platform/i18n/i18n"

/** The answers of this session that wait for a connection; each can be taken back until it is sent. */
const props = defineProps({ chat: { type: Object, required: true } })

const { t } = useI18n()
const answers = computed(() =>
  Object.entries(props.chat.answersOut || {}).map(([id, tab]) => {
    const message = props.chat._findWidgetMessage(tab, id)
    if (!message) return { id, said: "", about: tab }
    const said = isAsked(message) ? endOf(message.payload, message, t) : answerLine({ spec: message.payload, resolution: message }, t)
    return { id, said, about: promptSummary(message) }
  }),
)
</script>
