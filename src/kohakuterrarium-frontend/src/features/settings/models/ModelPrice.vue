<template>
  <span v-if="text" data-model-price> · {{ text }}</span>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** What a million tokens of a model cost, when KT knows it. */
const props = defineProps({ model: { type: String, required: true } })

const { t } = useI18n()
const known = ref(null)
const text = computed(() => {
  if (known.value?.subscription) return t("settings.models.bySubscription")
  const price = known.value?.price
  return price ? t("settings.models.price", { input: price.input, output: price.output }) : ""
})

watch(
  () => props.model,
  async (model) => {
    known.value = null
    try {
      const answer = await settingsAPI.getModelPrice(model)
      if (model === props.model) known.value = answer
    } catch {
      // The line is left out.
    }
  },
  { immediate: true },
)
</script>
