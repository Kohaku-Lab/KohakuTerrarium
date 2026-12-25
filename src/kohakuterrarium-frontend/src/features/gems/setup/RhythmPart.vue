<template>
  <div class="flex flex-col gap-1.5" role="radiogroup" :aria-label="t('gems.setup.rhythm')">
    <span :class="LABEL">{{ t("gems.setup.rhythm") }}</span>
    <ChoiceRow v-for="kind in RHYTHMS" :key="kind" :picked="draft.settings.rhythm === kind" :title="t(`gems.rhythm.${kind}`)" :aside="amount(kind)" :data-test="`gem-rhythm-${kind}`" @pick="pick(kind)">
      <span class="block mt-0.5" :class="HINT">{{ t(`gems.rhythm.${kind}About`) }}</span>
      <DayLine class="mt-2" :rhythm="kind" :fixed="timesOf(draft.settings, slots, kind)" />
    </ChoiceRow>
    <span class="flex flex-wrap items-center gap-x-4 gap-y-1" :class="HINT">
      <span class="flex items-center gap-1.5"><span class="w-2 h-2 rounded-full border-2 border-solid border-amber" />{{ t("gems.setup.dotFixed") }}</span>
      <span class="flex items-center gap-1.5"><span class="w-2 h-2 rounded-full bg-aquamarine" />{{ t("gems.setup.dotOwn") }}</span>
    </span>
    <span v-if="line" :class="HINT" data-test="gem-month">{{ line }}</span>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { gemsAPI } from "@/features/gems/api"
import { RHYTHMS, timesOf } from "@/features/gems/model/rhythm"
import ChoiceRow from "@/features/gems/setup/ChoiceRow.vue"
import DayLine from "@/features/gems/setup/DayLine.vue"
import { HINT, LABEL } from "@/features/gems/setup/words"
import { formatTokens } from "@/design/format/usage"
import { useI18n } from "@/platform/i18n/i18n"

/** How the Gem spends its day, and what that uses in a month, about. */
const props = defineProps({
  // Rhythm → the times it has of its own.
  slots: { type: Object, required: true },
  // The Gem that has it; without one it is for a new one.
  gem: { type: String, default: "" },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()

const month = ref(null)
watch(
  () => draft.value.model,
  async (model) => {
    const answer = await gemsAPI.month({ model, gem: props.gem }).catch(() => null)
    if (model === draft.value.model) month.value = answer
  },
  { immediate: true },
)

const said = (kind) => {
  const { tokens, usd } = month.value.rhythms[kind]
  return { tokens: formatTokens(tokens), usd }
}
function amount(kind) {
  if (!month.value) return ""
  const values = said(kind)
  return t(values.usd ? "gems.month.usd" : "gems.month.tokens", values)
}
const line = computed(() => {
  if (!month.value) return ""
  const values = said(draft.value.settings.rhythm)
  return t(`gems.month.${month.value.measured ? "measured" : "guess"}${values.usd ? "Usd" : ""}`, values)
})

function pick(kind) {
  draft.value.settings.rhythm = kind
  draft.value.settings.slots = []
}
</script>
