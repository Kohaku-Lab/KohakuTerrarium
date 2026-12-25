<template>
  <div class="kt-v2-card p-2 flex items-end gap-2 focus-within:border-iolite">
    <textarea ref="area" :value="modelValue" rows="1" class="flex-1 min-w-0 min-h-9 [@media(pointer:coarse)]:min-h-11 max-h-60 px-2 py-1.5 [@media(pointer:coarse)]:py-2.5 border-0 bg-transparent resize-none outline-none kt-text-body text-warm-800 dark:text-warm-100 placeholder:text-warm-500" :placeholder="placeholder" :aria-label="placeholder" :disabled="busy" data-test="say-box" @input="onInput" @keydown.enter="onEnter" />
    <button type="button" class="h-9 w-9 shrink-0 rounded-lg bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-40 flex items-center justify-center" :disabled="busy || !modelValue.trim()" :title="t('chat.subagent.send')" :aria-label="t('chat.subagent.send')" data-test="say-send" @click="$emit('send')"><span :class="busy ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-arrow-up'" /></button>
  </div>
</template>

<script setup>
import { nextTick, onMounted, ref, watch } from "vue"

import { shouldSendOnEnter } from "@/features/chat/composer/chatInput"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"

/** A box to write one message in: Enter sends, Shift+Enter begins a line, as Enter does in the layout for touch. It takes the focus unless the user types elsewhere. */
const props = defineProps({
  modelValue: { type: String, required: true },
  placeholder: { type: String, default: "" },
  busy: { type: Boolean, default: false },
  autofocus: { type: Boolean, default: true },
})
const emit = defineEmits(["update:modelValue", "send"])

const { t } = useI18n()
const { byFinger } = useShellKind()
const area = ref(null)

function fit() {
  const el = area.value
  if (!el) return
  el.style.height = "auto"
  el.style.height = `${el.scrollHeight}px`
}

function onInput(event) {
  emit("update:modelValue", event.target.value)
}

function onEnter(event) {
  if (!shouldSendOnEnter(event, { isTouch: byFinger.value })) return
  event.preventDefault()
  if (props.modelValue.trim() && !props.busy) emit("send")
}

defineExpose({ focus: () => area.value?.focus() })
watch(
  () => props.modelValue,
  () => nextTick(fit),
)
onMounted(() => {
  fit()
  const typing = document.activeElement?.matches?.("input, textarea, [contenteditable=true]")
  if (props.autofocus && !typing) area.value?.focus({ preventScroll: true })
})
</script>
