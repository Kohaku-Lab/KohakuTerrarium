<template>
  <span :class="covered ? 'opacity-60' : ''" :title="title" data-test="cost-short">{{ text }}</span>
</template>

<script setup>
import { computed } from "vue"

import { costIn } from "@/platform/cost/cost"
import { useI18n } from "@/platform/i18n/i18n"

/** The API price of a record in one short word, dimmed when a subscription pays it; the tooltip says so. */
const props = defineProps({
  record: { type: Object, required: true },
  digits: { type: Number, default: 3 },
})
const { t } = useI18n()

const cost = computed(() => costIn(props.record))
const covered = computed(() => cost.value.covered_tokens > 0)
const priced = computed(() => props.record.cost_usd != null)
const text = computed(() => (priced.value ? `$${cost.value.cost_usd.toFixed(props.digits)}` : "—"))
const title = computed(() => {
  const words = []
  if (covered.value) words.push(t("cost.subscription"))
  if (!priced.value) words.push(t("cost.unknown"))
  return words.join(" · ")
})
</script>
