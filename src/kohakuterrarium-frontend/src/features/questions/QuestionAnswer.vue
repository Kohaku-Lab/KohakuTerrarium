<template>
  <div class="flex flex-col gap-2 min-w-0" data-test="question-answer">
    <div v-if="spec.options?.length" class="flex flex-col gap-1.5">
      <div v-for="option in spec.options" :key="option.id">
        <button type="button" class="kt-question-option kt-v2-line" :data-test="`question-option-${option.id}`" @click="guard(() => send('submit', { selected: option.id }))">
          <span class="kt-question-number">{{ option.id }}</span>
          <span class="min-w-0">
            <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ option.label }}</span>
            <span v-if="option.description" class="block kt-text-caption text-warm-600 dark:text-warm-400">{{ option.description }}</span>
          </span>
        </button>
        <ShownList v-if="shownOf(option).length" class="mt-1.5 ml-8" :items="shownOf(option)" @open="$emit('open', $event)" />
      </div>
    </div>
    <div v-if="spec.takes_yes || spec.options?.length" class="flex flex-wrap gap-2">
      <el-button v-if="spec.takes_yes" type="primary" data-test="question-yes" @click="guard(() => send('yes'))">{{ remarks.length ? t("question.yesWith", { n: remarks.length }) : t("question.yes") }}</el-button>
      <el-button class="!ml-0" data-test="question-no" @click="guard(() => send('no'))">{{ t("question.no") }}</el-button>
    </div>
    <!-- In a narrow card the button stands below the field, which keeps room for words. -->
    <div class="flex gap-2 items-end flex-wrap" data-kept-typing>
      <el-input :aria-label="t(remarks.length ? 'question.andMore' : 'question.ownWords')" v-model="text" type="textarea" :autosize="{ minRows: 1, maxRows: 10 }" :placeholder="spec.placeholder || t(remarks.length ? 'question.andMore' : 'question.ownWords')" class="flex-1 !min-w-[min(100%,15rem)]" data-test="question-words" @keydown="onKey" />
      <el-button :type="spec.takes_yes || spec.options?.length ? '' : 'primary'" :disabled="!text.trim() && !remarks.length" data-test="question-send" @click="submit">{{ remarks.length ? t("question.sendRemarks", { n: remarks.length }) : t("chat.widget.send") }}</el-button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElButton, ElInput } from "element-plus"

import { keepTypedAnswer, typedAnswer } from "@/features/chat/widgets/legacy/typedAnswers"
import { allShown } from "@/features/questions/model"
import ShownList from "@/features/questions/shown/ShownList.vue"
import { remarksOf } from "@/features/questions/remarks"
import { useSettledTap } from "@/features/shell/waiting/useSettledTap"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The answers to one open question: its options or yes and no by one press, and always
 * words of one's own. What is typed, and the remarks on places, go with any of them.
 * With `pictures`, `open(item)` asks to see what an option shows.
 */
const props = defineProps({
  id: { type: String, required: true },
  spec: { type: Object, required: true },
  // What the options show stands under each of them.
  pictures: { type: Boolean, default: false },
})
const emit = defineEmits(["answer", "open"])

const { t } = useI18n()
const { guard } = useSettledTap()
const shownOf = (option) =>
  props.pictures
    ? allShown(props.spec)
        .filter((item) => item.option === String(option.id))
        .map((item) => ({ ...item, pick: "" }))
    : []
const text = ref(typedAnswer(props.id))
const remarks = computed(() => remarksOf(props.id).map(({ place, text }) => ({ place, text })))

watch(text, (now) => keepTypedAnswer(props.id, now))
watch(
  () => typedAnswer(props.id),
  (now) => now.trim() !== text.value.trim() && (text.value = now),
)

function send(action, values = {}) {
  const said = text.value.trim()
  emit("answer", action, { ...values, ...(said && { text: said }), ...(remarks.value.length && { remarks: remarks.value }) })
}

function submit() {
  if (text.value.trim() || remarks.value.length) send("submit")
}

function onKey(event) {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return
  event.preventDefault()
  submit()
}
</script>

<style scoped>
.kt-question-option {
  display: flex;
  align-items: flex-start;
  gap: 0.625rem;
  width: 100%;
  min-height: 2.5rem;
  padding: 0.5rem 0.75rem;
  border-width: 1px;
  border-style: solid;
  border-radius: 0.5rem;
  background: transparent;
  text-align: left;
  cursor: pointer;
}
.kt-question-option:hover {
  border-color: var(--kg-edge-iolite);
  background: color-mix(in srgb, var(--kg-mark-iolite) 6%, transparent);
}
@media (pointer: coarse) {
  .kt-question-option,
  .el-button {
    min-height: 44px;
  }
  :deep(.el-textarea__inner) {
    min-height: 44px !important;
    padding-block: 0.625rem;
  }
}
.kt-question-number {
  color: var(--kg-muted);
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: var(--kt-fs-caption);
  line-height: 1.25rem;
}
</style>
