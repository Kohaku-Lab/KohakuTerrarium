<template>
  <AppSheet v-if="compact" full :title="message.payload.title || vt('side.question.title')" body-class="flex flex-col" test-id="symbiont-question" @close="$emit('close')" @back="$emit('close')">
    <QuestionView class="flex-1" :message="message" :versions="versions" :show="show" @answer="(action, values) => $emit('answer', message.eventId, action, values)" />
  </AppSheet>
  <aside v-else class="kt-v2-panel kt-v2-edge w-[46%] shrink-0 border-l flex flex-col" data-test="symbiont-question">
    <header class="kt-v2-line h-10 shrink-0 flex items-center gap-2 px-3 border-b kt-text-body font-medium text-warm-700 dark:text-warm-200">
      <span class="i-carbon-help shrink-0 text-warm-500" /><span class="flex-1 min-w-0 truncate">{{ message.payload.title || vt("side.question.title") }}</span>
      <button type="button" class="i-carbon-close shrink-0 text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="vt('side.close')" :aria-label="vt('side.close')" data-test="symbiont-question-close" @click="$emit('close')" />
    </header>
    <QuestionView class="flex-1" :message="message" :versions="versions" :show="show" @answer="(action, values) => $emit('answer', message.eventId, action, values)" />
  </aside>
</template>

<script setup>
import AppSheet from "@/design/sheet/AppSheet.vue"
import QuestionView from "@/features/questions/QuestionView.vue"
import { useV2T } from "@/features/session/model/v2Strings"

/** All of one question of an outside agent, beside its timeline or, `compact`, over it. */
defineProps({
  message: { type: Object, required: true },
  versions: { type: Array, required: true },
  show: { type: String, default: "" },
  compact: { type: Boolean, default: false },
})
defineEmits(["close", "answer"])

const vt = useV2T()
</script>
