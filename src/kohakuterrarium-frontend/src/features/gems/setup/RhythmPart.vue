<template>
  <div class="flex flex-col gap-1.5" role="radiogroup" :aria-label="t('gems.setup.rhythm')">
    <span :class="LABEL">{{ t("gems.setup.rhythm") }}</span>
    <ChoiceRow v-for="kind in RHYTHMS" :key="kind" :picked="draft.settings.rhythm === kind" :title="t(`gems.rhythm.${kind}`)" :aside="price(kind)" :data-test="`gem-rhythm-${kind}`" @pick="pick(kind)">
      <span class="block mt-0.5" :class="HINT">{{ t(`gems.rhythm.${kind}About`) }}</span>
      <DayLine class="mt-2" :rhythm="kind" :fixed="timesOf(draft.settings, slots, kind)" />
    </ChoiceRow>
    <span class="flex flex-wrap items-center gap-x-4 gap-y-1" :class="HINT">
      <span class="flex items-center gap-1.5"><span class="w-2 h-2 rounded-full border-2 border-solid border-amber" />{{ t("gems.setup.dotFixed") }}</span>
      <span class="flex items-center gap-1.5"><span class="w-2 h-2 rounded-full bg-aquamarine" />{{ t("gems.setup.dotOwn") }}</span>
    </span>
    <span :class="HINT">{{ hint }}</span>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { RHYTHMS, WAKES, costOf, roughly, timesOf } from "@/features/gems/model/rhythm"
import ChoiceRow from "@/features/gems/setup/ChoiceRow.vue"
import DayLine from "@/features/gems/setup/DayLine.vue"
import { HINT, LABEL } from "@/features/gems/setup/words"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { useModelPrices } from "@/platform/cost/modelPrice"
import { useI18n } from "@/platform/i18n/i18n"

/** How the Gem spends its day, and what that costs about. */
const props = defineProps({
  // Rhythm → the times it has of its own.
  slots: { type: Object, required: true },
  standard: { type: String, default: "" },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
const nameOfModel = useModelNames()

const model = computed(() => draft.value.model || props.standard)
const priceOf = useModelPrices(() => [model.value])
const known = computed(() => priceOf(model.value))
const hint = computed(() => {
  if (model.value && !known.value) return ""
  if (!known.value?.price) return t("gems.setup.costUnknown")
  return t(known.value.subscription ? "gems.setup.costSubscription" : "gems.setup.costHint", { model: nameOfModel(model.value) })
})

function price(kind) {
  const cost = costOf(kind, known.value?.price)
  return cost !== null ? t("gems.setup.aDay", { usd: roughly(cost) }) : t("gems.setup.wakes", { n: WAKES[kind] })
}

function pick(kind) {
  draft.value.settings.rhythm = kind
  draft.value.settings.slots = []
}
</script>
