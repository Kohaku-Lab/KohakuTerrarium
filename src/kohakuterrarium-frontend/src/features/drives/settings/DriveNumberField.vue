<template>
  <label class="flex items-center justify-between gap-2">
    <span class="kt-text-caption text-warm-500 min-w-0">{{ label }}</span>
    <el-input-number :model-value="modelValue" size="small" controls-position="right" :min="min" :max="max" :step="step" class="!w-28 shrink-0" @change="onChange" />
  </label>
</template>

<script setup>
const props = defineProps({
  modelValue: { type: Number, default: 0 },
  label: { type: String, default: "" },
  min: { type: Number, default: undefined },
  max: { type: Number, default: undefined },
  step: { type: Number, default: 1 },
})

const emit = defineEmits(["update:modelValue"])

/** An emptied field is the least there may be. */
const onChange = (value) => emit("update:modelValue", Number.isFinite(value) ? value : (props.min ?? 0))
</script>
