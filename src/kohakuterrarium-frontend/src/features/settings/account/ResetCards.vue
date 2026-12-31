<template>
  <details data-reset-cards class="kt-text-caption">
    <FoldSummary>{{ t("providers.cards", { count: cards.length }) }}</FoldSummary>
    <div v-for="card in cards" :key="card.id" class="mt-2 flex items-start justify-between gap-3" data-reset-card>
      <div class="min-w-0 flex-1">
        <p class="m-0 text-warm-700 dark:text-warm-300 break-words">{{ t(`providers.cards.${card.kind}`) }}</p>
        <time v-if="formatDateTime(card.expires_at)" :title="formatDateTime(card.expires_at)" class="text-warm-500">{{ t("settings.account.resetExpires", { value: formatDateTime(card.expires_at, "compact") }) }}</time>
      </div>
      <KButton v-if="next.has(card)" size="sm" data-reset-card-use :disabled="!!usingId" @click="emit('use', card)">{{ t("providers.cards.use") }}</KButton>
    </div>
  </details>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import FoldSummary from "@/design/FoldSummary.vue"
import { useI18n } from "@/platform/i18n/i18n"

import { formatDateTime } from "./usageFormat"

/** The cards that refill the limits of a subscription, the next to expire first; of each kind only that one can be used. Emits `use` with it. */
const props = defineProps({
  cards: { type: Array, required: true },
  usingId: { type: String, default: "" },
})
const emit = defineEmits(["use"])

const { t } = useI18n()
const next = computed(() => {
  const first = new Map()
  for (const card of props.cards) if (!first.has(card.kind)) first.set(card.kind, card)
  return new Set(first.values())
})
</script>
