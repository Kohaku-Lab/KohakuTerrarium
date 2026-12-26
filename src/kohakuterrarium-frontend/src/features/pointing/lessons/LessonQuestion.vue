<template>
  <section v-if="!busy && mayAsk(id)" class="kt-v2-edge kt-v2-card rounded-xl border p-4 flex flex-col gap-3" role="group" :aria-label="t(`lesson.${id}.title`)" :data-test="`lesson-ask-${id}`">
    <p class="m-0 flex gap-2.5 kt-text-body leading-relaxed text-warm-800 dark:text-warm-100"><span class="i-carbon-idea shrink-0 mt-1 text-iolite dark:text-iolite-light" aria-hidden="true" />{{ t(`lesson.${id}.ask`) }}</p>
    <div class="flex flex-wrap items-center gap-2">
      <button type="button" :class="PRIMARY" :data-test="`lesson-ask-${id}-yes`" @click="show">{{ t("lesson.ask.yes") }}</button>
      <button type="button" :class="SECONDARY" :data-test="`lesson-ask-${id}-no`" @click="declineLesson(id)">{{ t("lesson.ask.no") }}</button>
    </div>
  </section>
</template>

<script setup>
import { onMounted } from "vue"

import { PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import { loadKept } from "@/features/pointing/lessons/kept"
import { askLesson, declineLesson, mayAsk } from "@/features/pointing/lessons/lessons"
import { useI18n } from "@/platform/i18n/i18n"

/** Asks somebody new, once, whether they want lesson `id` of this page; either answer is kept. */
const props = defineProps({
  id: { type: String, required: true },
  /** Something goes on here, or the user knows the page already. */
  busy: { type: Boolean, default: false },
})

const { t } = useI18n()
onMounted(loadKept)

function show() {
  // Also while a model is connected first, the question is answered.
  declineLesson(props.id)
  void askLesson(props.id, t)
}
</script>
