<template>
  <div class="h-full flex flex-col items-center justify-center px-6 pb-10">
    <div class="w-full max-w-xl flex flex-col gap-3">
      <h2 class="kt-text-h2 font-semibold text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]">{{ title }}</h2>
      <p class="kt-text-body text-warm-500">{{ hint }}</p>
      <SayBox v-model="text" :placeholder="placeholder" :busy="busy" @send="$emit('send', text)" />
      <button v-if="earlier" type="button" class="self-start kt-text-caption text-iolite dark:text-iolite-light hover:underline" :disabled="busy" data-test="raise-go-on" @click="$emit('send', '')">{{ t("raise.talk.goOn") }}</button>
      <p v-if="error" class="kt-text-caption text-coral [overflow-wrap:anywhere]" role="alert">{{ error }}</p>
    </div>
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

import SayBox from "./SayBox.vue"

/** Before a conversation is loaded: what it is for and the box that begins it. `send` with "" shows the one there was. */
defineProps({
  title: { type: String, required: true },
  hint: { type: String, required: true },
  placeholder: { type: String, required: true },
  busy: { type: Boolean, default: false },
  earlier: { type: Boolean, default: false },
  error: { type: String, default: "" },
})
defineEmits(["send"])

const { t } = useI18n()
const text = ref("")
</script>
