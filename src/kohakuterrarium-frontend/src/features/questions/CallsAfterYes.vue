<template>
  <div>
    <p class="m-0 mb-1 flex flex-wrap items-center gap-1.5 kt-text-caption kt-question-quiet">{{ t(spec.outside ? "question.thenOutside" : "question.then") }}<SiteChip v-if="spec.at || machine" :node-id="spec.at ? placeNode('', spec.at) : machine" always-show data-test="question-machine" /></p>
    <pre class="kt-question-calls"><span v-for="call in calls" :key="call.at" class="kt-question-call" :class="done.includes(call.at) ? 'is-done' : ''"><i v-if="done.includes(call.at)" class="i-carbon-checkmark text-sage" role="img" :aria-label="t('question.ran')" />{{ call.shown }}</span></pre>
    <p v-if="folder" class="m-0 mt-1 kt-text-caption kt-question-quiet break-words" data-test="question-folder">{{ t("interaction.runsIn", { path: folder }) }}</p>
  </div>
</template>

<script setup>
import { computed } from "vue"

import SiteChip from "@/features/cluster/SiteChip.vue"
import { placeNode } from "@/platform/api/placeNode"
import { useI18n } from "@/platform/i18n/i18n"

/** Calls that run after a yes, as they are, with where they run. `calls` are entries of `callsAfterYes`. */
const props = defineProps({
  spec: { type: Object, required: true },
  calls: { type: Array, required: true },
  machine: { type: String, default: "" },
})
const { t } = useI18n()
const done = computed(() => props.spec.done || [])
const folder = computed(() => props.spec.at_folder || props.calls.find((call) => call.cwd)?.cwd || "")
</script>

<style src="./calls.css"></style>
