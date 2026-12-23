<template>
  <span class="flex flex-col gap-0.5" data-test="cost-amount">
    <span :class="TONES[parts.main.kind]">{{ say(parts.main) }}</span>
    <span v-for="note in parts.notes" :key="note.kind" class="kt-text-caption text-warm-500">{{ say(note) }}</span>
  </span>
</template>

<script setup>
import { computed } from "vue"

import { costParts } from "@/platform/cost/cost"
import { useI18n } from "@/platform/i18n/i18n"

/** A cost in words: the amount to pay, what a subscription pays, and what has no known price. */
const props = defineProps({
  cost: { type: Object, required: true },
  digits: { type: Number, default: 4 },
})
const { t } = useI18n()

const parts = computed(() => costParts(props.cost))

const TONES = {
  amount: "font-mono text-iolite dark:text-iolite-light",
  subscription: "text-warm-700 dark:text-warm-200",
  unknown: "text-warm-500",
}

const count = (n) => new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n)

function say({ kind, usd, tokens }) {
  if (kind === "amount") return `$${usd.toFixed(props.digits)}`
  return t(`cost.${kind}`, { usd: usd?.toFixed(props.digits), n: tokens && count(tokens) })
}
</script>
