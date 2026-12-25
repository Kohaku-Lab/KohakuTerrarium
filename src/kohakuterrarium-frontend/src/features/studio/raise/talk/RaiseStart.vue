<template>
  <div class="h-full flex flex-col items-center justify-center px-6 pb-10">
    <div class="w-full max-w-xl flex flex-col gap-3">
      <h2 class="kt-text-h2 font-semibold text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]">{{ title }}</h2>
      <p class="kt-text-body text-warm-500">{{ hint }}</p>
      <SayBox ref="box" v-model="text" :data-control="control === 'studio.say' ? 'studio.say' : 'studio.try-say'" :placeholder="placeholder" :busy="busy" @send="send" />
      <button v-if="earlier" type="button" class="self-start kt-text-caption text-iolite dark:text-iolite-light hover:underline" :disabled="busy" data-test="raise-go-on" @click="$emit('send', '')">{{ t("raise.talk.goOn") }}</button>
      <p v-if="error" class="kt-text-caption text-coral [overflow-wrap:anywhere]" role="alert">{{ error }}</p>
    </div>
  </div>
</template>

<script setup>
import { nextTick, ref, watch } from "vue"

import { did } from "@/features/pointing/pointing"
import { useI18n } from "@/platform/i18n/i18n"

import SayBox from "./SayBox.vue"

/** Before a conversation is loaded: what it is for and the box that begins it. `send` with "" shows the one there was. */
const props = defineProps({
  title: { type: String, required: true },
  hint: { type: String, required: true },
  placeholder: { type: String, required: true },
  busy: { type: Boolean, default: false },
  earlier: { type: Boolean, default: false },
  error: { type: String, default: "" },
  /** `{text}` that the user goes on writing. */
  words: { type: Object, default: null },
  /** What a guide calls the box. */
  control: { type: String, default: "" },
})
const emit = defineEmits(["send", "told"])

const { t } = useI18n()
const text = ref("")
const box = ref(null)

function send() {
  emit("send", text.value)
  if (props.control) did(props.control)
}

watch(
  () => props.words,
  async (words) => {
    if (!words) return
    text.value = words.text
    emit("told")
    await nextTick()
    box.value?.focus()
  },
  { immediate: true, flush: "post" },
)
</script>
