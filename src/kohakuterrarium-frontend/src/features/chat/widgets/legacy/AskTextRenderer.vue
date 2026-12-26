<template>
  <div class="ui-event-card" :class="isResolved ? 'ui-event-done' : 'ui-event-open'">
    <div class="ui-event-header">
      <span class="i-carbon-chat text-iolite kt-text-body" />
      <span class="kt-text-body font-medium text-iolite">{{ t("chat.widget.inputRequested") }}</span>
      <span v-if="isResolved" class="kt-text-micro text-warm-400 ml-auto">{{ resolvedLabel }}</span>
    </div>
    <div v-if="spec.prompt" class="ui-event-prompt kt-text-body py-2">{{ spec.prompt }}</div>
    <!-- In a narrow card the buttons stand below the field, which keeps room for words. -->
    <div v-if="!isResolved" class="flex gap-2 items-end flex-wrap" data-kept-typing>
      <AnswerField v-model="textValue" :placeholder="spec.placeholder || t('chat.widget.replyPlaceholder')" :rows="spec.multiline ? 3 : 1" autofocus class="flex-1 !min-w-[min(100%,12rem)] [@media(pointer:coarse)]:!min-w-[min(100%,7rem)]" @send="onSubmit" />
      <div class="contents [@media(pointer:coarse)]:flex gap-2">
        <el-button type="primary" :disabled="!textValue.trim()" @click="onSubmit">{{ t("chat.widget.send") }}</el-button>
        <el-button @click="host.send('cancel', {})">{{ t("common.cancel") }}</el-button>
      </div>
    </div>
    <div v-else-if="repliedValues?.text" class="kt-text-body text-warm-500 whitespace-pre-wrap break-words" data-test="ui-event-answer">→ {{ repliedValues.text }}</div>
    <div v-if="isResolved && unsent" class="kt-text-body" data-test="ui-event-unsent">
      <div class="kt-text-caption text-warm-500 dark:text-warm-400">{{ t("chat.widget.unsent") }}</div>
      <div class="whitespace-pre-wrap break-words select-text">{{ unsent }}</div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElButton } from "element-plus"

import { useResolution } from "./legacyShared.js"
import AnswerField from "@/features/questions/AnswerField.vue"
import { keepTypedAnswer, typedAnswer } from "@/features/questions/typedAnswers.js"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  widget: { type: Object, required: true },
  host: { type: Object, required: true },
})

const { t } = useI18n()
const spec = computed(() => props.widget.spec || {})
const { isResolved, resolvedLabel, repliedActionId, repliedValues } = useResolution(props)
const textValue = ref(typedAnswer(props.widget.id) || spec.value.default || "")
watch(textValue, (text) => keepTypedAnswer(props.widget.id, text))
// What was typed when the question ended without this answer; pressing Cancel gave it up.
const unsent = computed(() => {
  const text = typedAnswer(props.widget.id)
  return repliedActionId.value === "cancel" || text === repliedValues.value?.text ? "" : text
})

function onSubmit() {
  if (!textValue.value.trim()) return
  props.host.send("submit", { text: textValue.value })
}
</script>
