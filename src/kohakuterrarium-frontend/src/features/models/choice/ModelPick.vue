<template>
  <ModelSwitcherShared />
</template>

<script setup>
import { useSettingPicker } from "@/features/models/choice/settingContext"
import ModelSwitcherShared from "@/features/models/switcher/ModelSwitcherShared.vue"

/** A setting that is a model, chosen with the usual model picker. `save(value)` keeps it and answers the value it kept. */
const props = defineProps({
  value: { type: String, default: "" },
  save: { type: Function, required: true },
  none: { type: String, default: "" }, // what is shown without a model
  disabled: { type: Boolean, default: false },
  context: Boolean, // the length of the context is part of the choice
})

useSettingPicker({
  value: () => props.value,
  save: (selector) => props.save(selector),
  none: () => props.none,
  disabled: () => props.disabled,
  context: props.context,
})
</script>
