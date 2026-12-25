<template>
  <span v-if="text" data-model-price> · {{ text }}</span>
  <button v-if="missing" type="button" class="ml-1.5 text-iolite hover:underline" data-action="give-price" @click="emit('give')">{{ t("settings.models.ownPrice.give") }}</button>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** What a million tokens of a model cost, from `known`, the server's answer; without a price the way to give one. */
const props = defineProps({ known: { type: Object, default: null } })
const emit = defineEmits(["give"])

const { t } = useI18n()
const missing = computed(() => Boolean(props.known) && !props.known.subscription && !props.known.price)
const text = computed(() => {
  if (props.known?.subscription) return t("settings.models.bySubscription")
  if (missing.value) return t("settings.models.ownPrice.none")
  const price = props.known?.price
  if (!price) return ""
  const said = t("settings.models.price", { input: price.input, output: price.output })
  return props.known.own ? `${said} (${t("settings.models.ownPrice.yours")})` : said
})
</script>
