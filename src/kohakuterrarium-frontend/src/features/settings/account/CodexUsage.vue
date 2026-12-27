<template>
  <div class="flex flex-col gap-3 empty:hidden" data-provider="codex">
    <div v-if="initial" data-skeleton class="h-8 rounded bg-warm-200 dark:bg-warm-700 animate-pulse" aria-hidden="true" />
    <template v-else>
      <p v-if="error" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light">{{ error }}</p>
      <p v-if="stale" data-stale class="m-0 kt-text-caption text-amber-shadow dark:text-amber-light">{{ t("settings.account.codex.stale", { value: staleAt }) }}</p>
      <template v-if="usage?.status === 'ok'">
        <div v-for="snap in snapshots" :key="snap.limit_id" data-snapshot class="flex flex-col gap-2">
          <h4 v-if="hasHeading(snap)" class="m-0 kt-text-caption font-medium text-warm-600 dark:text-warm-300">{{ snap.limit_name || snap.limit_id || t("settings.account.defaultLimit") }}</h4>
          <div class="grid grid-cols-2 tight:grid-cols-1 gap-x-8 gap-y-3">
            <UsageWindow v-for="(window, i) in windowsOf(snap)" :key="i" :label="windowLabel(window.window_minutes, t)" :window="window" />
          </div>
          <p v-if="creditsOf(snap)" class="m-0 kt-text-caption text-warm-500" data-credits>{{ t("settings.account.credits") }} {{ creditsOf(snap) }}</p>
          <p v-if="snap.rate_limit_reached_type" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light">{{ t("settings.account.overageLimitReached") }}</p>
        </div>
        <p v-if="usage.promo_message" class="m-0 kt-text-caption text-warm-500">{{ usage.promo_message }}</p>

        <details v-if="credits.length" data-reset-credits class="kt-text-caption">
          <FoldSummary>{{ t("providers.resets", { count: credits.length }) }}</FoldSummary>
          <div v-for="credit in credits" :key="credit.id" class="mt-2 flex items-start justify-between gap-3">
            <div class="min-w-0 flex-1">
              <p class="m-0 text-warm-700 dark:text-warm-300 break-words">{{ credit.title || credit.reset_type || t("settings.account.resetCredit") }}</p>
              <p v-if="credit.description" class="m-0 text-warm-500 break-words">{{ credit.description }}</p>
              <time v-if="formatCreditExpiry(credit.expires_at)" :datetime="credit.expires_at" :title="formatCreditExpiry(credit.expires_at, 'full')" class="text-warm-500">{{ t("settings.account.resetExpires", { value: formatCreditExpiry(credit.expires_at) }) }}</time>
            </div>
            <KButton size="sm" data-reset-redeem :disabled="!!redeemingId" @click="emit('redeem', credit)">{{ t("settings.account.resetRedeem") }}</KButton>
          </div>
        </details>
      </template>
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import FoldSummary from "@/design/FoldSummary.vue"
import { useI18n } from "@/platform/i18n/i18n"

import { formatCreditExpiry, windowLabel } from "./usageFormat"
import UsageWindow from "./UsageWindow.vue"

/** What is left of a ChatGPT subscription: its windows, bought credits, and the resets one may take. Emits `redeem` with one of these. */
const props = defineProps({
  usage: { type: Object, default: null },
  initial: { type: Boolean, default: false },
  error: { type: String, default: "" },
  stale: { type: Boolean, default: false },
  staleAt: { type: String, default: "" },
  redeemingId: { type: String, default: "" },
})
const emit = defineEmits(["redeem"])

const { t } = useI18n()
const snapshots = computed(() => props.usage?.snapshots || [])
const credits = computed(() => props.usage?.reset_credits?.credits || [])
const windowsOf = (snap) => [snap.primary, snap.secondary].filter(Boolean)

/** Without bought credits there is nothing to say: "none" would read as used up. */
function creditsOf({ credits: bought }) {
  if (bought?.unlimited) return t("settings.account.unlimited")
  return bought?.has_credits && Number(bought.balance) > 0 ? String(bought.balance) : ""
}

function hasHeading(snap) {
  if (snapshots.value.length > 1) return true
  const name = String(snap.limit_name || snap.limit_id || "")
  return !["", "codex", "default"].includes(name.trim().toLowerCase())
}
</script>
