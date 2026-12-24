<template>
  <div class="ui-event-card" :class="{ 'ui-event-done': isResolved }">
    <div class="ui-event-header">
      <span class="i-carbon-chat text-iolite kt-text-body" />
      <span class="kt-text-body font-medium text-iolite">{{ t("chat.widget.inputRequested") }}</span>
      <span v-if="isResolved" class="kt-text-micro text-warm-400 ml-auto">{{ resolvedLabel }}</span>
    </div>
    <div v-if="spec.prompt" class="kt-text-body py-2 px-1">{{ spec.prompt }}</div>
    <!-- At a narrow sidebar width the input + Send + Cancel cannot share a
         row; ``flex-wrap`` drops the buttons below the input instead of
         overflowing the card, and the min-width floor stops the flex-1
         input from collapsing to 0px. -->
    <div v-if="!isResolved" class="flex gap-2 items-stretch flex-wrap" data-kept-typing>
      <el-input v-model="textValue" :placeholder="spec.placeholder || t('chat.widget.replyPlaceholder')" :type="spec.multiline ? 'textarea' : 'text'" :autosize="spec.multiline ? { minRows: 3, maxRows: 12 } : false" autofocus class="flex-1 !min-w-[4rem]" @keydown.enter.exact.prevent="onSubmit" />
      <el-button type="primary" :disabled="!textValue.trim()" @click="onSubmit">{{ t("chat.widget.send") }}</el-button>
      <el-button @click="host.send('cancel', {})">{{ t("common.cancel") }}</el-button>
    </div>
    <div v-else-if="repliedValues?.text" class="kt-text-body text-warm-500 italic px-1 whitespace-pre-wrap break-words" data-test="ui-event-answer">→ {{ repliedValues.text }}</div>
    <div v-if="isResolved && unsent" class="kt-text-body px-1" data-test="ui-event-unsent">
      <div class="kt-text-caption text-warm-500 dark:text-warm-400">{{ t("chat.widget.unsent") }}</div>
      <div class="whitespace-pre-wrap break-words select-text">{{ unsent }}</div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElButton, ElInput } from "element-plus"

import { useResolution } from "./legacyShared.js"
import { keepTypedAnswer, typedAnswer } from "./typedAnswers.js"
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
