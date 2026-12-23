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
import { computed, watch } from "vue"
import { ElMessage } from "element-plus"

import { useModelInventory } from "@/features/models/inventory/useModelInventory"
import ModelSwitcherShared from "@/features/models/switcher/ModelSwitcherShared.vue"
import { provideModelSwitcherContext } from "@/features/models/switcher/modelSwitcherContext"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"

/** A setting that is one of a few `options` or a model, which the usual model picker chooses. `save(value)` keeps it and answers the value it kept. */
const props = defineProps({
  value: { type: String, default: "" },
  options: { type: Array, required: true },
  save: { type: Function, required: true },
  label: { type: String, default: "" },
  disabled: { type: Boolean, default: false },
})

const ANOTHER = "\0another"
const { t } = useI18n()
const isOption = (value) => props.options.some((option) => option.value === value)
const shown = computed(() => (isOption(props.value) ? props.value : ANOTHER))
let openPicker = () => {}

async function choose(value) {
  if (value === ANOTHER) return openPicker()
  try {
    await props.save(value)
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}

provideModelSwitcherContext({
  instance: computed(() => (props.disabled ? null : { id: "setting" })),
  isTerrarium: computed(() => false),
  targetOptions: computed(() => []),
  selectedTarget: computed(() => "setting"),
  currentModel: computed(() => (isOption(props.value) ? "" : props.value)),
  selectTarget: () => {},
  switchModel: ({ selector }) => props.save(selector),
  inventory: useModelInventory(),
  onHostChange: (callback) => watch(getRuntimeScope, () => callback(), { flush: "sync" }),
  onOpenRequest: (callback) => {
    openPicker = callback
    return () => (openPicker = () => {})
  },
  setting: true,
})
</script>
