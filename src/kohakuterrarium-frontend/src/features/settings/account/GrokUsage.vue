<template>
  <div class="flex flex-col gap-3 empty:hidden" data-provider="grok">
    <div v-if="initial" data-skeleton class="h-8 rounded bg-warm-200 dark:bg-warm-700 animate-pulse" aria-hidden="true" />
    <template v-else>
      <p v-if="error" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light">{{ error }}</p>
      <p v-if="stale" data-stale class="m-0 kt-text-caption text-amber-shadow dark:text-amber-light">{{ t("settings.account.grok.stale", { value: staleAt }) }}</p>
      <p v-if="unread" class="m-0 kt-text-caption text-warm-500">{{ unread }}</p>
      <template v-else-if="usage?.status === 'ok'">
        <div class="grid grid-cols-2 tight:grid-cols-1 gap-x-8 gap-y-3"><UsageWindow :label="periodLabel" :window="usage.window || {}" /></div>
        <details v-if="products.length || prepaid" class="kt-text-caption" data-usage-details>
          <FoldSummary>{{ t("settings.account.grok.breakdown") }}</FoldSummary>
          <ul v-if="products.length" class="m-0 mt-2 p-0 list-none flex flex-wrap gap-x-5 gap-y-1 text-warm-700 dark:text-warm-300">
            <li v-for="(product, index) in products" :key="`${product.name}-${index}`" class="flex gap-2 min-w-0">
              <span class="break-words min-w-0">{{ compactProductLabel(product.name) || t("settings.account.grok.unknown") }}</span>
              <span class="tabular-nums shrink-0">{{ percentOf(product) }}</span>
            </li>
          </ul>
          <p v-if="prepaid" class="m-0 mt-1 text-warm-500" data-credits>{{ t("settings.account.grok.extraCreditsLabel") }} {{ prepaid }}</p>
        </details>
      </template>
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import FoldSummary from "@/design/FoldSummary.vue"
import { useI18n } from "@/platform/i18n/i18n"

import { compactProductLabel, finiteNumber, formatPercentLabel, periodKind, windowLabel } from "./usageFormat"
import UsageWindow from "./UsageWindow.vue"

/** What is left of a Grok subscription: its one window, and for whom it was used. */
const props = defineProps({
  usage: { type: Object, default: null },
  initial: { type: Boolean, default: false },
  error: { type: String, default: "" },
  stale: { type: Boolean, default: false },
  staleAt: { type: String, default: "" },
})

const { t } = useI18n()
const products = computed(() => (Array.isArray(props.usage?.products) ? props.usage.products : []))
const prepaid = computed(() => finiteNumber(props.usage?.prepaid_balance) || "")
const percentOf = (product) => (formatPercentLabel(product?.used_percent) ? `${formatPercentLabel(product.used_percent)}%` : t("settings.account.grok.unknown"))

const DAY = 24 * 60
const periodLabel = computed(() => {
  const kind = periodKind(props.usage?.window?.period)
  return kind === "monthly" ? t("settings.account.grok.monthly") : windowLabel(kind === "weekly" ? 7 * DAY : null, t)
})

const UNREAD = {
  unsupported: "settings.account.grok.unsupported",
  unavailable: "settings.account.grok.unavailable",
  no_data: "settings.account.grok.noData",
}
const unread = computed(() => (UNREAD[props.usage?.status] ? t(UNREAD[props.usage.status]) : ""))
</script>
