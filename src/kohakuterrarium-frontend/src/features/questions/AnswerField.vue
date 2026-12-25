<template>
  <el-input ref="field" type="textarea" resize="none" class="kt-answer-field" :rows="rows" :model-value="modelValue" @update:model-value="$emit('update:modelValue', $event)" @keydown="onKey" />
</template>

<script setup>
import { nextTick, onMounted, ref, watch } from "vue"
import { ElInput } from "element-plus"

import { shouldSendOnEnter } from "@/features/chat/composer/chatInput"
import { useShellKind } from "@/platform/device/useShellKind"
import { fitToText } from "@/platform/keyboard/fitToText"

/**
 * The field for an answer in words: `rows` high at first, it grows with its text. Enter emits
 * `send` and Shift+Enter begins a line; by finger Enter begins a line too, as in the message box.
 */
const props = defineProps({
  modelValue: { type: String, required: true },
  rows: { type: Number, default: 1 },
})
const emit = defineEmits(["update:modelValue", "send"])

const { byFinger } = useShellKind()
const field = ref(null)
const fit = () => fitToText(field.value?.textarea)

function onKey(event) {
  if (event.defaultPrevented || !shouldSendOnEnter(event, { isTouch: byFinger.value })) return
  event.preventDefault()
  emit("send")
}

onMounted(fit)
watch(
  () => props.modelValue,
  () => nextTick(fit),
)

defineExpose({ focus: () => field.value?.focus() })
</script>

<style scoped>
.kt-answer-field :deep(.el-textarea__inner) {
  field-sizing: content;
  max-height: 16rem;
}
@media (pointer: coarse) {
  .kt-answer-field :deep(.el-textarea__inner) {
    min-height: 44px !important;
    padding-block: 0.625rem;
  }
}
</style>
