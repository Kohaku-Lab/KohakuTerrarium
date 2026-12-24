<template>
  <p v-if="used || hasCost(entry.cost)" class="m-0 kt-text-caption tabular-nums text-warm-600 dark:text-warm-400" data-test="diary-cost">{{ parts.join(" · ") }}</p>
</template>

<script setup>
import { computed } from "vue"

import { formatTokens } from "@/design/format/usage"
import { costIn, hasCost } from "@/platform/cost/cost"
import { useCostWords } from "@/platform/cost/costWords"
import { useI18n } from "@/platform/i18n/i18n"

/** What a wake took: minutes, money where it is known, and the tokens, with those that were read again from the cache apart. */
const props = defineProps({ entry: { type: Object, required: true } })
const { t } = useI18n()
const wordsOf = useCostWords()

const tokens = computed(() => ({ in: 0, cached: 0, out: 0, ...props.entry.tokens }))
const used = computed(() => tokens.value.in + tokens.value.out > 0)
const money = computed(() => {
  const { cost } = props.entry
  if (!hasCost(cost)) return []
  const { main, notes } = wordsOf(costIn(cost), cost.cost_usd < 0.01 ? 4 : 2)
  return [main, ...notes].map((one) => one.text)
})
const parts = computed(() => {
  const minutes = Math.max(1, Math.round((props.entry.ended - props.entry.started) / 60))
  const counts = Object.fromEntries(Object.entries(tokens.value).map(([kind, n]) => [kind, formatTokens(n)]))
  return [t("gems.diary.took", { n: minutes }), ...money.value, ...(used.value ? [t("gems.diary.tokens", counts)] : [])]
})
</script>
