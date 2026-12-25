<template>
  <div class="flex flex-col gap-2">
    <p class="kt-text-caption text-warm-500 leading-relaxed">
      {{ t("studio.module.optionsSchema.intro") }}
    </p>
    <ParamsTable :params="modelValue" @update:params="$emit('update:modelValue', $event)" />
  </div>
</template>

<script setup>
import ParamsTable from "@/features/studio/module/forms/ParamsTable.vue"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()

defineProps({
  /** Array of {name, type_hint, default, required, description}. */
  modelValue: { type: Array, default: () => [] },
})

defineEmits(["update:modelValue"])
</script>
