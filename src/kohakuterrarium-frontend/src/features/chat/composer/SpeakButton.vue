<template>
  <button v-if="hears" type="button" class="kt-chat-composer__action--speak" :aria-label="t('chat.composer.speak')" :title="t('chat.composer.speak')" :disabled="disabled || listening" data-test="composer-speak" @mousedown.prevent @click="listen"><span class="i-carbon-microphone" aria-hidden="true" /></button>
</template>

<script setup>
import { ref } from "vue"

import { hand, handAndHear } from "@/platform/device/phoneApp"
import { useI18n } from "@/platform/i18n/i18n"

/** Speaking in the app of a phone: a screen of the phone listens and writes, and `heard` gives the text. Nothing elsewhere. */
defineProps({ disabled: { type: Boolean, default: false } })
const emit = defineEmits(["heard"])

const { t, locale } = useI18n()
const hears = hand("can").speak === true
const listening = ref(false)

async function listen() {
  listening.value = true
  try {
    const { text } = await handAndHear("speak", { language: locale.value || "" }, "spoken")
    if (text) emit("heard", text)
  } finally {
    listening.value = false
  }
}
</script>
