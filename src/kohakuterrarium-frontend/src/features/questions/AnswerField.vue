<template>
  <el-input ref="field" type="textarea" resize="none" :enterkeyhint="screenKey" class="kt-answer-field" :rows="rows" :model-value="modelValue" @update:model-value="$emit('update:modelValue', $event)" @keydown="onKey" />
</template>

<script setup>
import { nextTick, onMounted, ref, watch } from "vue"
import { ElInput } from "element-plus"

import { useSendKey } from "@/platform/keyboard/send/useSendKey"
import { fitToText } from "@/platform/keyboard/fitToText"

/**
 * The field for an answer in words: `rows` high at first, it grows with its text. It emits
 * `send` at the key that sends in the message box.
 */
const props = defineProps({
  modelValue: { type: String, required: true },
  rows: { type: Number, default: 1 },
})
const emit = defineEmits(["update:modelValue", "send"])

const { screenKey, isSendKey } = useSendKey()
const field = ref(null)
const fit = () => fitToText(field.value?.textarea)

function onKey(event) {
  if (event.defaultPrevented || !isSendKey(event)) return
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
