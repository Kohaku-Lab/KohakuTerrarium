<template>
  <div class="p-4 grid gap-3 grid-cols-[repeat(auto-fit,minmax(12rem,1fr))] tight:grid-cols-1">
    <label class="flex flex-col gap-1" data-control="model.provider">
      <span :class="LABEL">{{ t("settings.models.field.provider") }}</span>
      <el-select :model-value="provider" size="small" class="w-full" :placeholder="t('settings.models.field.providerPlaceholder')" data-field="provider" @update:model-value="(value) => emit('provider', value)">
        <el-option v-for="backend in backends" :key="backend.name" :value="backend.name" :label="backend.available === false ? `${providerLabel(backend.name)} · ${t('settings.models.noKey')}` : providerLabel(backend.name)" />
      </el-select>
    </label>
    <label class="flex flex-col gap-1" data-control="model.id">
      <span :class="LABEL">{{ t("settings.models.field.model") }}</span>
      <el-input v-model="model" size="small" placeholder="gpt-6.2-sol" data-field="model" />
    </label>
    <label v-if="!named" class="flex flex-col gap-1" data-control="model.name">
      <span :class="LABEL">{{ t("settings.models.field.name") }}</span>
      <el-input v-model="name" size="small" :placeholder="model || t('settings.models.nameLikeId')" data-field="name" />
    </label>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** Which model of which provider it is, and what KT calls it; `named` when that name is settled. */
defineProps({
  provider: { type: String, default: "" },
  backends: { type: Array, default: () => [] },
  providerLabel: { type: Function, required: true },
  named: Boolean,
})
const emit = defineEmits(["provider"])
const model = defineModel("model", { type: String, default: "" })
const name = defineModel("name", { type: String, default: "" })

const LABEL = "kt-text-caption text-warm-500"
const { t } = useI18n()
</script>
