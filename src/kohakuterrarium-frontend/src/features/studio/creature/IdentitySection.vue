<template>
  <section class="kt-v2-card p-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
    <KField v-if="!plain" :label="t('studio.creature.identity.name')">
      <KInput :model-value="config.name || ''" @update:model-value="$emit('patch', 'name', $event)" />
    </KField>
    <KField v-if="!plain" :label="t('studioApp.create.model')">
      <ModelField :config="config" @patch="(path, value) => $emit('patch', path, value)" />
    </KField>
    <KField :label="t('studio.creature.identity.description')" class="sm:col-span-2">
      <KInput :model-value="config.description || ''" :placeholder="t('studio.creature.identity.noDescription')" @update:model-value="$emit('patch', 'description', $event)" />
    </KField>
  </section>
</template>

<script setup>
import KField from "@/features/studio/common/KField.vue"
import KInput from "@/features/studio/common/KInput.vue"
import { useI18n } from "@/platform/i18n/i18n"

import ModelField from "./ModelField.vue"

/** Who the creature is: its name, its model and what it is for. */
const { t } = useI18n()

defineProps({
  config: { type: Object, default: () => ({}) },
  /** Without the name and the model, which stand elsewhere on the page. */
  plain: Boolean,
})
defineEmits(["patch"])
</script>
