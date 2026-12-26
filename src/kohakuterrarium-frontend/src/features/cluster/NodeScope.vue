<template>
  <div class="flex items-center gap-2 empty:hidden">
    <SitePicker :model-value="modelValue" :label="t('settings.providers.targetNode')" @update:model-value="$emit('update:modelValue', $event)" />
    <span v-if="hint && modelValue && modelValue !== '_host'" class="kt-text-caption text-amber-shadow dark:text-amber-light">{{ hint }}</span>
  </div>
</template>

<script setup>
import SitePicker from "@/features/cluster/SitePicker.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The node a node-scoped section edits; the picker hides itself on a single-node install. `hint` is said while it is another computer. */
defineProps({ modelValue: { type: String, default: "_host" }, hint: { type: String, default: "" } })
defineEmits(["update:modelValue"])

const { t } = useI18n()
</script>
