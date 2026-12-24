<template>
  <p v-if="used.length" class="m-0 kt-text-caption tabular-nums text-warm-600 dark:text-warm-400" data-test="diary-cost">{{ parts.join(" · ") }}</p>
</template>

<script setup>
import { computed } from "vue"

import { costIn, hasCost } from "@/platform/cost/cost"
import { useCostWords } from "@/platform/cost/costWords"
import { useTokenWords } from "@/platform/cost/tokenWords"
import { useI18n } from "@/platform/i18n/i18n"

/** What a wake took: minutes, money where it is known, and the tokens, with those that were read again from the cache apart. */
const props = defineProps({ entry: { type: Object, required: true } })
const { t } = useI18n()
const wordsOf = useCostWords()
const tokenWords = useTokenWords()

const money = computed(() => {
  const { cost } = props.entry
  if (!hasCost(cost)) return []
  const { main, notes } = wordsOf(costIn(cost), cost.cost_usd < 0.01 ? 4 : 2)
  return [main, ...notes].map((one) => one.text)
})
const used = computed(() => {
  const { tokens } = props.entry
  return [...money.value, ...(tokens?.in || tokens?.out ? [tokenWords(tokens)] : [])]
})
const parts = computed(() => {
  const minutes = Math.max(1, Math.round((props.entry.ended - props.entry.started) / 60))
  return [t("gems.diary.took", { n: minutes }), ...used.value]
})
</script>
