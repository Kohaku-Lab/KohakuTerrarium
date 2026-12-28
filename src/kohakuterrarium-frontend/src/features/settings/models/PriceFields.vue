<template>
  <SettingsGroup :title="t('settings.models.ownPrice.title')" :description="hint" :data-place="place">
    <div class="p-4 grid gap-3 grid-cols-[repeat(auto-fit,minmax(8rem,1fr))] tight:grid-cols-2">
      <label v-for="part in PRICE_PARTS" :key="part" class="flex flex-col gap-1">
        <span class="kt-text-caption text-warm-500">{{ t(`settings.models.ownPrice.${part}`) }}</span>
        <NumberInput :model-value="modelValue[part]" size="small" :min="0" :controls="false" :value-on-clear="null" class="!w-full" :placeholder="usual(part)" :data-field="`price.${part}`" @update:model-value="emit('update:modelValue', { ...modelValue, [part]: $event ?? null })" />
      </label>
    </div>
  </SettingsGroup>
</template>

<script setup>
import { computed } from "vue"

import NumberInput from "@/design/form/NumberInput.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import { PRICE_PARTS } from "@/features/settings/models/ownPrice"
import { useI18n } from "@/platform/i18n/i18n"

/** What the user pays for a million tokens of a model, in dollars; empty: the price KT knows holds. */
const props = defineProps({
  modelValue: { type: Object, required: true },
  known: { type: Object, default: null }, // what the server says of its price
  place: { type: String, default: undefined },
})
const emit = defineEmits(["update:modelValue"])
const { t } = useI18n()

/** A price KT knows by itself is shown in the empty fields. */
const makers = computed(() => (props.known?.own ? null : props.known?.price))
const usual = (part) => (makers.value?.[part] != null ? String(makers.value[part]) : "")

const hint = computed(() => {
  if (props.known?.subscription) return t("settings.models.ownPrice.subscription")
  return t(`settings.models.ownPrice.${props.known && !props.known.price ? "unknown" : "hint"}`)
})
</script>
