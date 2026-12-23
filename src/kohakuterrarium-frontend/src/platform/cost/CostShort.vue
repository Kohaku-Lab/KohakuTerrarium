<template>
  <span :class="covered ? 'opacity-60' : ''" :title="title" data-test="cost-short">{{ text }}</span>
</template>

<script setup>
import { computed } from "vue"

import { costIn } from "@/platform/cost/cost"
import { useCostWords } from "@/platform/cost/costWords"

/** The API price of a record in one short word, dimmed when a subscription pays all of it; the tooltip says who pays. */
const props = defineProps({
  record: { type: Object, required: true },
  digits: { type: Number, default: 3 },
})
const wordsOf = useCostWords()

const cost = computed(() => costIn(props.record, 1))
const words = computed(() => wordsOf(cost.value, props.digits))
const priced = computed(() => props.record.cost_usd != null)
const covered = computed(() => words.value.main.kind === "subscription")
const text = computed(() => (priced.value ? `$${cost.value.cost_usd.toFixed(props.digits)}` : "—"))
const title = computed(() => {
  const { main, notes } = words.value
  if (main.kind === "amount" && !notes.length) return undefined
  return [main, ...notes].map((line) => line.text).join(" · ")
})
</script>
