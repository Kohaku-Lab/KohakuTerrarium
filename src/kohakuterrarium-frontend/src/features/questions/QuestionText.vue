<template>
  <div class="flex flex-col gap-2.5 min-w-0">
    <MarkdownRenderer v-if="spec.text" class="kt-text-body" :content="spec.text" data-test="question-text" />
    <slot />
    <p v-if="spec.yes" class="m-0 kt-text-body" data-test="question-yes-means">
      <span class="kt-question-quiet">{{ t("question.yesMeans") }}</span> {{ spec.yes }}
    </p>
    <CallsAfterYes v-if="after.open.length" :spec="spec" :calls="after.open" :machine="machine" data-test="question-then" />
    <details v-if="after.folded.length" data-test="question-details">
      <FoldSummary class="kt-text-caption">{{ t("question.details") }}</FoldSummary>
      <CallsAfterYes class="mt-1" :spec="spec" :calls="after.folded" :machine="machine" />
    </details>
    <details v-if="spec.ran?.length" :open="full" data-test="question-ran">
      <summary class="kt-text-caption kt-question-quiet cursor-pointer">
        {{ t("question.itRan", { n: spec.ran.length }) }}<span v-if="failed" class="text-amber-shadow dark:text-amber-light" data-test="question-ran-failed"> · {{ t("question.someFailed", { n: failed }) }}</span>
      </summary>
      <pre class="kt-question-calls mt-1"><span v-for="(call, i) in spec.ran" :key="i" class="kt-question-call"><i v-if="spec.ran_worked?.[i]" class="i-carbon-checkmark text-sage" role="img" :aria-label="t('question.endedWell')" /><i v-else-if="spec.ran_worked?.[i] === false" class="i-carbon-warning-alt text-amber" aria-hidden="true" />{{ call }}<span v-if="spec.ran_worked?.[i] === false" class="text-amber-shadow dark:text-amber-light">{{ "  " + t("question.failed") }}</span></span></pre>
    </details>
    <p v-if="spec.undo" class="m-0 kt-text-caption kt-question-quiet" data-test="question-undo">{{ t("question.undo", { how: spec.undo }) }}</p>
    <p v-if="spec.until" class="m-0 kt-text-caption text-amber-shadow dark:text-amber-light" data-test="question-until">{{ t("question.until", { when: spec.until }) }}</p>
    <div v-for="(one, i) in spec.said || []" :key="`said-${i}`" class="kt-question-said" data-test="question-said">
      <p class="m-0 kt-text-caption kt-question-quiet">{{ t("question.said", { who: one.by }) }}</p>
      <p class="m-0 kt-text-body whitespace-pre-wrap">{{ one.text }}</p>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import FoldSummary from "@/design/FoldSummary.vue"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import CallsAfterYes from "@/features/questions/CallsAfterYes.vue"
import { callsAfterYes } from "@/features/questions/model"
import { useI18n } from "@/platform/i18n/i18n"

/** What a question says: its text, the slot for what to look at, what a yes does, what was run, how to undo it and what managers said to it. `machine`: the one its creature runs on when that is not the server. */
const props = defineProps({ spec: { type: Object, required: true }, full: { type: Boolean, default: false }, machine: { type: String, default: "" } })
const { t } = useI18n()
const after = computed(() => callsAfterYes(props.spec))
const failed = computed(() => (props.spec.ran_worked || []).filter((one) => one === false).length)
</script>

<style scoped>
.kt-question-said {
  padding-left: 0.625rem;
  border-left: 2px solid rgba(160, 160, 160, 0.4);
  overflow-wrap: anywhere;
}
</style>
