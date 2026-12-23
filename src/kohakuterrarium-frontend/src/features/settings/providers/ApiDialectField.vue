<template>
  <label class="flex flex-col gap-1">
    <span class="kt-text-caption text-warm-500">{{ t("settings.apiDialect.label") }}</span>
    <el-select :model-value="modelValue ?? DEFAULT_DIALECT" size="small" class="w-full" :disabled="disabled" :aria-label="t('settings.apiDialect.label')" data-field="api_dialect" @update:model-value="emit('update:modelValue', $event === DEFAULT_DIALECT ? null : $event)">
      <el-option :value="DEFAULT_DIALECT" :label="t(inherit ? 'settings.apiDialect.inherit' : 'settings.apiDialect.auto')" />
      <el-option v-for="dialect in DIALECTS" :key="dialect" :value="dialect" :label="dialect" />
    </el-select>
    <span v-if="effective" class="kt-text-caption text-warm-500" data-effective-api-dialect>{{ t("settings.apiDialect.effective", { dialect: effective }) }}</span>
  </label>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

const DEFAULT_DIALECT = "default"
const DIALECTS = ["generic", "gemini", "anthropic", "opencode-go"]

defineProps({
  modelValue: { type: String, default: null },
  effective: { type: String, default: null },
  inherit: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(["update:modelValue"])
const { t } = useI18n()
</script>
