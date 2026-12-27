<template>
  <label v-if="tools.length" class="flex items-start gap-2.5 kt-text-body text-warm-700 dark:text-warm-200" data-test="package-tools">
    <input type="checkbox" class="mt-1" :checked="modelValue" :disabled="disabled" data-test="package-tools-switch" @change="$emit('update:modelValue', $event.target.checked)" />
    <span class="min-w-0"
      >{{ t("worksAt.packages") }}<span class="block kt-text-caption text-warm-500 break-words">{{ t("worksAt.packages.hint", { tools: tools.join(", ") }) }}</span></span
    >
  </label>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** The one switch for tools of packages that do not say where they work. */
defineProps({
  modelValue: { type: Boolean, default: false },
  tools: { type: Array, default: () => [] },
  disabled: { type: Boolean, default: false },
})
defineEmits(["update:modelValue"])
const { t } = useI18n()
</script>
