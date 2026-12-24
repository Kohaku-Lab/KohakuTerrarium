<template>
  <PromptSheet v-if="reading" :key="reading.key" :item="reading" :session="waiting.sessionName(reading.sessionId)" :depth="2" @close="close" @back="readingKey = ''" @answer="(id, values) => answer(reading, id, values)" />
  <AppSheet v-else :title="t('touch.waiting.title', { n: openCount(items) })" test-id="waiting-sheet" @close="close">
    <WaitingList @read="readingKey = $event.key" @answer="answer" />
  </AppSheet>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import PromptSheet from "@/features/shell/waiting/PromptSheet.vue"
import WaitingList from "@/features/shell/waiting/WaitingList.vue"
import { openCount } from "@/features/shell/waiting/model"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { useI18n } from "@/platform/i18n/i18n"

/** Everything that waits for the user, by session, answered here; it closes with the last answer. */
const { t } = useI18n()
const waiting = useWaiting()
const items = waiting.all
const readingKey = ref("")
const reading = computed(() => items.value.find((item) => item.key === readingKey.value) || null)
function close() {
  waiting.open.value = false
}

function answer(item, id, values) {
  if (waiting.answer(item, id, values)) readingKey.value = ""
}

watch(
  () => items.value.length + waiting.unsent.value.length,
  (n) => n || close(),
)
</script>
