<template>
  <div class="flex flex-wrap items-center gap-2 min-w-0">
    <el-select :model-value="shown" size="small" class="!w-64 !max-w-full" :disabled="disabled" :empty-values="[undefined]" :aria-label="label" data-test="model-choice" @change="choose">
      <el-option v-for="option in options" :key="option.value" :value="option.value" :label="option.label" />
      <el-option :value="ANOTHER" :label="t('modelChoice.another')" data-test="model-choice-another" />
    </el-select>
    <div v-show="shown === ANOTHER" class="min-w-0" data-test="model-choice-model"><ModelSwitcherShared /></div>
  </div>
</template>

<script setup>
import { computed } from "vue"
import { ElMessage } from "element-plus"

import { useSettingPicker } from "@/features/models/choice/settingContext"
import ModelSwitcherShared from "@/features/models/switcher/ModelSwitcherShared.vue"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** A setting that is one of a few `options` or a model, which the usual model picker chooses. `save(value)` keeps it and answers the value it kept. */
const props = defineProps({
  value: { type: String, default: "" },
  options: { type: Array, required: true },
  save: { type: Function, required: true },
  label: { type: String, default: "" },
  disabled: { type: Boolean, default: false },
  context: Boolean, // the length of the context is part of the choice
  length: { type: Number, default: null }, // what the conversation is kept to with every model
})

const ANOTHER = "\0another"
const { t } = useI18n()
const isOption = (value) => props.options.some((option) => option.value === value)
const shown = computed(() => (isOption(props.value) ? props.value : ANOTHER))

async function choose(value) {
  if (value === ANOTHER) return openPicker()
  try {
    await props.save(value)
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}

const openPicker = useSettingPicker({
  value: () => (isOption(props.value) ? "" : props.value),
  save: (selector) => props.save(selector),
  disabled: () => props.disabled,
  context: props.context,
  length: () => props.length,
})
</script>
