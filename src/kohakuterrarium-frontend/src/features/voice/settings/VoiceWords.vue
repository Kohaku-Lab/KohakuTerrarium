<template>
  <div class="flex flex-col gap-1.5">
    <div :id="titleId" class="kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("voiceModel.words") }}</div>
    <p :id="hintId" class="m-0 kt-text-caption text-warm-600 dark:text-warm-400">{{ t("voiceModel.wordsHint") }}</p>
    <el-input v-model="typed" type="textarea" :autosize="{ minRows: 2, maxRows: 8 }" spellcheck="false" :aria-labelledby="titleId" :aria-describedby="hintId" data-test="voice-words" @blur="save" />
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, useId, watch } from "vue"
import { ElInput } from "element-plus"

import { useI18n } from "@/platform/i18n/i18n"

/** The names the user says and wants written as they are; kept when the field is left. */
const props = defineProps({
  words: { type: Array, required: true },
  save: { type: Function, required: true },
})
const { t } = useI18n()
const titleId = useId()
const hintId = useId()
const typed = ref("")
watch(
  () => props.words,
  (words) => (typed.value = words.join("\n")),
  { immediate: true },
)

function save() {
  const words = typed.value
    .split(/[\n,，、]/)
    .map((word) => word.trim())
    .filter(Boolean)
  if (words.join("\n") !== props.words.join("\n")) void props.save(words)
}
onBeforeUnmount(save)
</script>
