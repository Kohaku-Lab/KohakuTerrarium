<template>
  <div>
    <WaitingList :items="items" :narrow="narrow" :open="open" @answer="answer" @read="readingKey = $event.key" />
    <PromptSheet v-if="reading" :key="reading.key" :item="reading" :session="waiting.sessionName(reading.sessionId)" @close="readingKey = ''" @back="readingKey = ''" @answer="(id, values) => answer(reading, id, values)" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import PromptSheet from "@/features/waiting/PromptSheet.vue"
import WaitingList from "@/features/waiting/WaitingList.vue"
import { useWaiting } from "@/features/waiting/useWaiting"

/** The list of what waits for the user, or `items` of it, with the answers and the sheet of a whole call. */
defineProps({ items: { type: Array, default: null }, narrow: { type: Boolean, default: false }, open: { type: Function, default: null } })

const waiting = useWaiting()
const readingKey = ref("")
const reading = computed(() => waiting.items.value.find((item) => item.key === readingKey.value) || null)

function answer(item, id, values) {
  if (waiting.answer(item, id, values)) readingKey.value = ""
}
</script>
