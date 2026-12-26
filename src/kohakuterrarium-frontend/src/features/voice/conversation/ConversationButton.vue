<template>
  <button type="button" class="kt-talk-button" :class="{ 'is-on': talk.on.value }" :title="title" :aria-label="title" :aria-pressed="talk.on.value" :disabled="disabled" data-test="talk-button" @mousedown.prevent @click="talk.toggle()"><span class="i-carbon-headset" /></button>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** Begins and ends talking with a conversation. */
const props = defineProps({
  talk: { type: Object, required: true }, // of `useConversation`
  disabled: { type: Boolean, default: false },
})
const { t } = useI18n()
const title = computed(() => t(props.talk.on.value ? "talk.end" : "talk.begin"))
</script>

<style scoped>
.kt-talk-button.is-on {
  color: var(--kg-ink-coral);
}
</style>
