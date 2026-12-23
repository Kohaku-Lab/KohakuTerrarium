<template>
  <span class="flex flex-col gap-0.5 leading-snug" data-test="cost-amount">
    <span :class="TONES[words.main.kind]">{{ words.main.text }}</span>
    <span v-for="note in words.notes" :key="note.kind" class="kt-text-caption leading-snug font-normal text-warm-500">{{ note.text }}</span>
  </span>
</template>

<script setup>
import { computed } from "vue"

import { useCostWords } from "@/platform/cost/costWords"

/** A cost in words: the amount to pay, with what a subscription pays and what has no known price in small. */
const props = defineProps({
  cost: { type: Object, required: true },
  digits: { type: Number, default: 4 },
})
const wordsOf = useCostWords()
const words = computed(() => wordsOf(props.cost, props.digits))

const TONES = {
  amount: "font-mono text-iolite dark:text-iolite-light",
  subscription: "text-warm-700 dark:text-warm-200",
  unknown: "text-warm-500",
}
</script>
