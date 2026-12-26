<template>
  <button v-if="canRead()" type="button" class="msg-action-btn" :title="title" :aria-label="title" data-test="read-aloud" @click="press">
    <span :class="on ? 'i-carbon-stop-filled' : 'i-carbon-volume-up'" class="kt-text-body" />
  </button>
</template>

<script setup>
import { computed } from "vue"

import { canRead, readAloud, reading, stopReading } from "@/features/voice/reading/reader"
import { useI18n } from "@/platform/i18n/i18n"

/** Reads one message aloud at once, whatever is read by itself, or ends it. */
const props = defineProps({
  id: { type: String, required: true },
  who: { type: String, default: "" },
  text: { type: Function, required: true },
})
const { t } = useI18n()
const on = computed(() => reading.value?.key === props.id)
const title = computed(() => t(on.value ? "voice.stopReading" : "voice.read"))

function press() {
  if (on.value) return stopReading()
  readAloud({ key: props.id, who: props.who, text: props.text(), atOnce: true })
}
</script>
