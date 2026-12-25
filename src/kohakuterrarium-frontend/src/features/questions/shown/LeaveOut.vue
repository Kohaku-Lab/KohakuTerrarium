<template>
  <button type="button" class="kt-leave-out kt-tap-around" :class="out ? 'is-out' : ''" :aria-pressed="out" :aria-label="`${t('question.leaveOut')}: ${place}`" :data-test="`question-leave-${place}`" @click="toggleRemark(version, remark)"><span v-if="out" class="i-carbon-subtract-alt" />{{ t(out ? "question.leftOut" : "question.leaveOut") }}</button>
</template>

<script setup>
import { computed } from "vue"

import { hasRemark, toggleRemark } from "@/features/questions/remarks"
import { useI18n } from "@/platform/i18n/i18n"

/** Says that a yes to the question `version` shall not take the part `place`: a remark like any other. */
const props = defineProps({ version: { type: String, required: true }, place: { type: String, required: true } })
const { t } = useI18n()
const remark = computed(() => ({ place: props.place, text: t("question.leaveThisOut") }))
const out = computed(() => hasRemark(props.version, remark.value))
</script>

<style scoped>
.kt-leave-out {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 0.25rem;
  min-height: 1.75rem;
  padding: 0 0.375rem;
  border: 0;
  border-radius: 0.375rem;
  background: transparent;
  color: var(--kg-muted);
  font-family: inherit;
  font-size: var(--kt-fs-caption);
  font-weight: 400;
  white-space: nowrap;
  cursor: pointer;
}
.kt-leave-out:hover {
  background: rgb(120 110 98 / 0.14);
}
.kt-leave-out.is-out {
  color: var(--color-text);
}
@media (pointer: coarse) {
  .kt-leave-out {
    min-height: 2.5rem;
  }
}
</style>
