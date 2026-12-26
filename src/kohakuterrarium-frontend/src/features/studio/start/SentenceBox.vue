<template>
  <form class="kt-v2-edge kt-v2-card rounded-xl border p-3 flex flex-col gap-2 focus-within:border-iolite transition-colors" data-test="studio-sentence" @submit.prevent="begin">
    <textarea ref="area" :value="modelValue" rows="3" :enterkeyhint="screenKey" class="[field-sizing:content] min-h-[calc(3lh+0.25rem)] w-full px-1.5 pt-1 border-0 bg-transparent outline-none resize-none kt-text-emphasis leading-relaxed text-warm-800 dark:text-warm-100 placeholder:text-warm-400 dark:placeholder:text-warm-500 max-h-64" :placeholder="t('raise.start.example')" :aria-label="t('raise.start.title')" :disabled="busy" data-region-start data-test="studio-sentence-text" data-control="studio.sentence" @input="onInput" @keydown="onKey" />
    <div class="flex flex-wrap items-center gap-x-1 gap-y-2">
      <button type="button" :class="QUIET" :disabled="busy" data-test="studio-starter-blank" @click="$emit('empty')"><span class="i-carbon-document-blank" />{{ t("raise.start.empty") }}</button>
      <button type="button" :class="QUIET" :disabled="busy" data-test="studio-fork" @click="$emit('copy')"><span class="i-carbon-copy" />{{ t("raise.start.copy") }}</button>
      <button type="submit" class="ml-auto h-9 px-4 rounded-lg kt-text-body font-medium bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap flex items-center gap-1.5" :disabled="busy || !modelValue.trim()" data-test="studio-raise" data-control="studio.begin"><span :class="busy ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-return'" />{{ t("raise.start.begin") }}</button>
    </div>
  </form>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { useSendKey } from "@/platform/keyboard/send/useSendKey"
import { asked } from "@/features/studio/start/sentence"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"
import { fitToText } from "@/platform/keyboard/fitToText"

/** The sentence a creature begins with; the key that sends a message begins it. `empty` and `copy` begin without a sentence. */
const props = defineProps({
  modelValue: { type: String, default: "" },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(["update:modelValue", "begin", "empty", "copy"])

const QUIET = "h-9 px-2 rounded-lg kt-text-body text-warm-600 dark:text-warm-300 hover:bg-iolite/10 hover:text-iolite dark:hover:text-iolite-light disabled:opacity-50 whitespace-nowrap flex items-center gap-1.5"

const { t } = useI18n()
const { byFinger } = useShellKind()
const { screenKey, isSendKey } = useSendKey()
const area = ref(null)

const fit = () => fitToText(area.value)

function onInput(event) {
  emit("update:modelValue", event.target.value)
}

function onKey(event) {
  if (!isSendKey(event)) return
  event.preventDefault()
  begin()
}

function begin() {
  const said = props.modelValue.trim()
  if (said && !props.busy) emit("begin", said)
}

watch(
  () => props.modelValue,
  () => nextTick(fit),
)
watch(asked, () => area.value?.focus())
let width = 0
const observer =
  typeof ResizeObserver === "undefined"
    ? null
    : new ResizeObserver(([entry]) => {
        if (entry.contentRect.width === width) return
        width = entry.contentRect.width
        fit()
      })
onBeforeUnmount(() => observer?.disconnect())
onMounted(() => {
  fit()
  observer?.observe(area.value)
  if (!byFinger.value) area.value?.focus()
})
</script>
