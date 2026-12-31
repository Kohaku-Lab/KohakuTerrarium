<template>
  <button v-if="ending && !unfolded" type="button" class="kt-question-line kt-v2-line" aria-expanded="false" :title="t('chat.widget.expand')" data-test="question-line" @click="unfolded = true">
    <span class="shrink-0" :class="mark" />
    <span class="min-w-0 truncate" :class="resolution.waits ? 'max-w-1/4' : 'max-w-1/2'">{{ spec.title }}</span>
    <span class="min-w-0 flex-1 truncate text-warm-800 dark:text-warm-100" data-test="question-end"><span aria-hidden="true">→ </span>{{ ending }}</span>
    <span v-if="resolution.waits" class="shrink-0 kt-text-caption text-warm-500" data-test="question-unsent">{{ answerAwaits(resolution.waitsFor, t) }}</span>
    <span class="i-carbon-chevron-down shrink-0" />
  </button>
  <article v-else role="group" :aria-labelledby="`${titleId} ${stateId}`" class="kt-question kt-v2-card" :class="{ 'is-waiting': !ending && spec.wait !== false, 'is-over': ending }" :data-test="`question-${widget.id}`">
    <header class="flex items-start gap-2">
      <span class="shrink-0 mt-[3px]" :class="mark" />
      <h4 :id="titleId" class="m-0 min-w-0 flex-1 kt-text-emphasis font-semibold text-warm-800 dark:text-warm-100">{{ spec.title }}</h4>
      <span v-if="spec.number > 1" class="shrink-0 kt-text-caption text-warm-500" data-test="question-number">{{ t("pearl.version", { n: spec.number }) }}</span>
      <button v-if="page?.open && canOpen" type="button" class="kt-question-tool" :title="t('question.openWhole')" :aria-label="t('question.openWhole')" data-test="question-open" @click="page.open(widget.id, '')"><span class="i-carbon-side-panel-open rotate-180" /></button>
      <button v-if="ending" type="button" class="kt-question-tool" :title="t('chat.widget.minimize')" :aria-label="t('chat.widget.minimize')" @click="unfolded = false"><span class="i-carbon-chevron-up" /></button>
    </header>
    <p class="m-0 mt-0.5 mb-2 ml-6 kt-text-caption" :class="!ending && spec.wait !== false ? 'text-amber-shadow dark:text-amber-light' : 'text-warm-500'" :id="stateId" data-test="question-state">{{ state }}</p>
    <QuestionText :spec="spec" :machine="widget.machine"><ShownList :items="ending ? shown : shown.filter((item) => !item.option)" :version="leaves" @open="open" /></QuestionText>
    <QuestionAnswer v-if="answerable" :id="widget.id" class="mt-3" pictures :spec="spec" :machine="widget.machine" @open="open" @answer="(action, values) => props.host.send(action, values)" />
    <AnswerGiven v-else-if="ending" class="mt-3" :spec="spec" :resolution="resolution" />
  </article>
</template>

<script setup>
import { computed, ref, useId } from "vue"

import { ASKS_SIGN } from "@/design/signs"
import AnswerGiven from "@/features/questions/AnswerGiven.vue"
import QuestionAnswer from "@/features/questions/QuestionAnswer.vue"
import QuestionText from "@/features/questions/QuestionText.vue"
import { answerAwaits } from "@/features/questions/answerGiven"
import { allShown, endOf, hasParts } from "@/features/questions/model"
import { useQuestionHost } from "@/state/waiting/questionHost"
import ShownList from "@/features/questions/shown/ShownList.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One version of a question in the conversation: what it says, what to look at and the
 * answers; once it is over one line with what was said, which opens again.
 */
const props = defineProps({ widget: { type: Object, required: true }, host: { type: Object, required: true } })

const { t } = useI18n()
const page = useQuestionHost()
const unfolded = ref(false)
const titleId = useId()
const stateId = useId()
const spec = computed(() => props.widget.spec || {})
const resolution = computed(() => props.widget.resolution || {})
const away = computed(() => resolution.value.awayAt || "")
const ending = computed(() => endOf(spec.value, resolution.value, t))
const shown = computed(() => allShown(spec.value))
const answerable = computed(() => !ending.value && !page?.reading)
const leaves = computed(() => (answerable.value && hasParts(spec.value) ? props.widget.id : ""))
const canOpen = computed(() => shown.value.some((item) => item.kind === "file"))
const mark = computed(() => {
  const { repliedActionId, ended, waits } = resolution.value
  if (!ending.value) return spec.value.wait === false ? "i-carbon-document-view text-iolite dark:text-iolite-light" : ASKS_SIGN
  if (!repliedActionId || ended === "replaced" || waits) return "i-carbon-time"
  return repliedActionId === "no" ? "i-carbon-close text-warm-500" : "i-carbon-checkmark text-sage"
})
const state = computed(() => {
  if (ending.value) return resolution.value.waits ? answerAwaits(resolution.value.waitsFor, t) : t("interaction.answered")
  if (page?.reading) return t("question.reading")
  if (away.value) return t("interaction.getsLater", { machine: away.value })
  return t(spec.value.wait === false ? "question.goesOn" : "question.waits")
})

function open(item) {
  if (item.kind === "pearl" && page?.openPearl) page.openPearl(item)
  else if (page?.open) page.open(props.widget.id, item.key)
  else if (item.url) window.open(item.url, "_blank", "noopener")
}
</script>

<style scoped>
.kt-question {
  margin: 0.5rem 0;
  padding: 0.75rem 0.875rem;
  border-width: 1px;
  border-style: solid;
  overflow-wrap: anywhere;
}
.kt-question.is-waiting {
  border-color: rgba(212, 146, 10, 0.5);
}
.kt-question.is-over {
  background: transparent;
  color: var(--kg-muted);
}
.kt-question-tool {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  height: 1.5rem;
  border: 0;
  border-radius: 0.375rem;
  background: transparent;
  color: var(--kg-muted);
  cursor: pointer;
}
.kt-question-tool:hover {
  background: rgb(120 110 98 / 0.14);
}
.kt-question-line {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  min-height: 2rem;
  margin: 0.25rem 0;
  padding: 0.25rem 0.75rem;
  border-width: 1px;
  border-style: solid;
  border-radius: 0.5rem;
  background: transparent;
  color: var(--kg-muted);
  font-size: var(--kt-fs-caption);
  text-align: left;
  cursor: pointer;
}
.kt-question-line:hover {
  background: var(--color-card-hover, rgba(160, 160, 160, 0.12));
}
@media (pointer: coarse) {
  .kt-question-tool {
    width: 2.5rem;
    height: 2.25rem;
  }
}
</style>
